"""Experiment S01, made after the test and judged on validation wafers only: can the network learn from wafers without a label?

1. pictures   Make 64 x 64 pictures of all wafers without a label.
2. allowed    Leave out lots that hold a validation or test wafer, or nearly the same map as one of them.
3. teacher    The three networks of the final recipe answer for these wafers. Their average is the "soft label".
4. student    A new network learns from the labelled training wafers and from the soft labels.

python scripts/14_unlabelled.py                 steps 1 to 3 (skipped when their files exist), then students with seeds 0, 1 and 2
python scripts/14_unlabelled.py --steps 50      a short try: stop every student after 50 steps and save nothing

It needs about 3 GB of space in data/processed, 6 GB of memory on the GPU and one hour for each student.
"""
import csv
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, MODELS, PROCESSED, REPORTS, WaferMaps  # noqa: E402
from wafer.dataset import load_index, load_part  # noqa: E402
from wafer.images import resize_map  # noqa: E402
from wafer.inference import softmax  # noqa: E402
from wafer.metrics import scores  # noqa: E402
from wafer.models import build, to_layers  # noqa: E402
from wafer.train import Recipe, augment, gpu_temperature, predict  # noqa: E402

PICTURES, ALLOWED, TEACHER = (PROCESSED / f for f in ("unlabelled_64.npy", "unlabelled_ok.npy", "unlabelled_logits.npy"))
SAME = 0.90            # the same limit for "nearly the same map" as in wafer/data.py
EPOCHS, BATCH, LR = 12, 256, 5e-4
PLAIN = 60_000         # clear "none" wafers without a label in one epoch. There are far more, and they teach little.
TEMPERATURE = 0.706    # makes the confidence of the teacher honest (the value of the final model, rounded)
CLEAR = 0.8            # from this probability of "none" on, a wafer without a label counts as a clear "none"


def unlabelled() -> tuple[WaferMaps, np.ndarray]:
    with np.load(PROCESSED / "unlabelled_index.npz") as z:
        return WaferMaps(np.load(PROCESSED / "unlabelled_cells.npy", mmap_mode="r"), z["shapes"]), z["lot"]


def some_pictures(part: tuple[int, int]) -> None:
    maps, _ = unlabelled()
    out = np.load(PICTURES.with_suffix(".part.npy"), mmap_mode="r+")
    out[slice(*part)] = np.stack([resize_map(np.array(maps[i]), 64) for i in range(*part)])
    out.flush()


def pictures() -> None:
    n = len(unlabelled()[1])
    unfinished = PICTURES.with_suffix(".part.npy")
    np.lib.format.open_memmap(unfinished, mode="w+", dtype=np.uint8, shape=(n, 64, 64)).flush()
    at = np.linspace(0, n, 97).astype(int).tolist()
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(some_pictures, zip(at, at[1:])))
    unfinished.replace(PICTURES)


def fail_pattern(rows: list[np.ndarray]) -> torch.Tensor:
    """Each row is one map. The product of two such rows is the correlation of their failed dies."""
    m = torch.from_numpy(np.stack(rows)).cuda()
    dies, fail = (m > 0).float(), (m == 2).float()
    v = fail - fail.sum(1, keepdim=True) / dies.sum(1, keepdim=True) * dies
    return v / (v.norm(dim=1, keepdim=True) + 1e-6)


def allowed() -> np.ndarray:
    maps, lots = unlabelled()
    index = load_index()
    with np.load(PROCESSED / "maps.npz") as z:
        labelled = WaferMaps(z["cells"], z["shapes"])
    held = np.flatnonzero(index["split"] != "train")
    size, held_size = (m[:, 0].astype(np.int64) * 10_000 + m[:, 1] for m in (maps.shapes, labelled.shapes[held]))
    near = np.zeros(len(lots), bool)
    for s in np.intersect1d(size, held_size):
        ours, others = np.flatnonzero(size == s), fail_pattern([labelled[i].ravel() for i in held[held_size == s]])
        for a in range(0, len(ours), 8192):
            rows = fail_pattern([np.array(maps[i]).ravel() for i in ours[a:a + 8192]])
            best = torch.stack([(rows @ others[b:b + 16384].T).max(1).values for b in range(0, len(others), 16384)]).max(0).values
            near[ours[a:a + 8192]] = (best >= SAME).cpu().numpy()
    held_lots = np.unique(index["lot"][held])
    return ~np.isin(lots, held_lots) & ~np.isin(lots, np.unique(lots[near]))


@torch.no_grad()
def teacher() -> np.ndarray:
    x, nets = np.load(PICTURES, mmap_mode="r"), []
    for seed in (0, 1, 2):
        saved = torch.load(MODELS / "runs" / f"FINAL_s{seed}" / "best.pt", map_location="cpu", weights_only=True)
        r = Recipe(**saved["recipe"])
        net = build(r.model, r.width, r.depth, r.drop, False, r.fine)
        net.load_state_dict(saved["state"])
        nets.append(net.eval().cuda())
    out = np.empty((3, len(x), len(CLASSES)), np.float32)
    for a in range(0, len(x), 2048):
        batch = to_layers(torch.from_numpy(np.array(x[a:a + 2048])).cuda())
        with torch.autocast("cuda", dtype=torch.float16):
            for k, net in enumerate(nets):
                out[k, a:a + 2048] = net(batch).float().cpu().numpy()
    return out


def student(seed: int, stop: int = 0) -> None:
    name = "S01" if seed == 0 else f"S01_s{seed}"
    folder = MODELS / "runs" / name
    if (folder / "result.json").exists() and not stop:
        print(name, "is finished")
        return
    r = Recipe(name, model="resnet18", fine=True, flips=True, epochs=EPOCHS, batch=BATCH, lr=LR, smooth=0.05, seed=seed)
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.backends.cudnn.benchmark = True
    k, train, val = len(CLASSES), load_part("train", 64), load_part("val", 64)

    soft = softmax(np.load(TEACHER).mean(0) / TEMPERATURE)
    ok, clear = np.load(ALLOWED), soft[:, 0] >= CLEAR
    plain = np.random.default_rng(seed).choice(np.flatnonzero(ok & clear), 3 * PLAIN, replace=False)
    use = np.sort(np.concatenate([np.flatnonzero(ok & ~clear), plain]))
    labelled = np.eye(k, dtype=np.float32)[train["y"]] * (1 - r.smooth) + r.smooth / k
    x = torch.from_numpy(np.concatenate([train["x"], np.asarray(np.load(PICTURES, mmap_mode="r")[use])])).cuda()
    y = torch.from_numpy(np.concatenate([labelled, soft[use].astype(np.float32)])).cuda()
    is_plain = np.concatenate([np.zeros(len(labelled), bool), clear[use]])
    always, sometimes = np.flatnonzero(~is_plain), np.flatnonzero(is_plain)
    vx = torch.from_numpy(val["x"]).cuda()
    print(f"{name}: {len(labelled):,} wafers with a label, {len(always) - len(labelled):,} with a likely defect and no label", flush=True)

    net = build(r.model, r.width, r.depth, r.drop, r.pretrained, r.fine).cuda()
    weights = list(net.parameters())
    opt = torch.optim.AdamW([{"params": [p for p in weights if p.ndim > 1], "weight_decay": r.weight_decay},
                             {"params": [p for p in weights if p.ndim <= 1], "weight_decay": 0.0}], lr=LR, fused=True)
    scaler = torch.amp.GradScaler("cuda")
    steps = (len(always) + PLAIN) // BATCH
    total, warm, step, best, history, start = steps * EPOCHS, 475, 0, {"macro_f1": -1.0}, [], time.time()
    for epoch in range(EPOCHS):
        net.train()
        third = sometimes[epoch % 3::3][:PLAIN]          # other clear wafers in every epoch, all of them after three
        order = torch.from_numpy(np.random.default_rng((seed, epoch)).permutation(np.concatenate([always, third]))).cuda()
        for b in range(steps):
            i = order[b * BATCH:(b + 1) * BATCH]
            rate = LR * (step / warm if step < warm else 0.5 * (1 + math.cos(math.pi * (step - warm) / (total - warm))))
            for group in opt.param_groups:
                group["lr"] = rate
            with torch.autocast("cuda", dtype=torch.float16):
                z = net(to_layers(augment(x[i], r)))
            loss = -(y[i] * torch.log_softmax(z.float(), 1)).sum(1).mean()
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(weights, 5.0)
            scaler.step(opt)
            scaler.update()
            step += 1
            if step == stop:
                print(f"{name}: stopped after {step} steps, loss {loss.item():.3f}")
                return
            if step % 25 == 0:                           # short pauses when the GPU is warm
                heat = gpu_temperature()
                time.sleep(20 if heat >= 86 else 4 if heat >= 83 else 0)
        logits = predict(net, vx)
        now = scores(val["y"], logits.argmax(1))
        history.append(now["macro_f1"])
        print(f"{name} epoch {epoch + 1}/{EPOCHS} val macro F1 {now['macro_f1']:.4f} {(time.time() - start) / 60:.1f} min", flush=True)
        if now["macro_f1"] > best["macro_f1"]:
            best = now | {"epoch": epoch + 1}
            folder.mkdir(parents=True, exist_ok=True)
            torch.save({"recipe": asdict(r), "state": net.state_dict()}, folder / "best.pt")
            np.save(folder / "val_logits.npy", logits)
    result = {"recipe": asdict(r), "best": best, "last": now, "history": history, "minutes": (time.time() - start) / 60}
    (folder / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def table() -> None:
    """The same recipe with and without the wafers without a label, seed by seed."""
    lines = []
    for seed in (0, 1, 2):
        new, old = (json.loads((MODELS / "runs" / name / "result.json").read_text(encoding="utf-8"))
                    for name in ("S01" if seed == 0 else f"S01_s{seed}", f"FINAL_s{seed}"))
        old, now = old.get("best", old), new["best"]
        lines.append([seed, *(round(v, 4) for v in (old["macro_f1"], now["macro_f1"], now["macro_f1"] - old["macro_f1"], new["last"]["macro_f1"], new["minutes"]))])
    with open(REPORTS / "unlabelled_experiment.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["seed", "final_recipe_val_macro_f1", "with_unlabelled_val_macro_f1", "difference", "last_epoch_val_macro_f1", "minutes"], *lines])


def main() -> None:
    stop = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 0
    if not PICTURES.exists():
        pictures()
    if not ALLOWED.exists():
        np.save(ALLOWED, allowed())
    if not TEACHER.exists():
        np.save(TEACHER, teacher())
    for seed in (0, 1, 2):
        student(seed, stop)
    if not stop:
        table()


if __name__ == "__main__":
    main()
