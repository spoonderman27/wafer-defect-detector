"""Train one recipe. The run writes a log, saves a checkpoint after every epoch and can continue after a stop."""
import json
import math
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .common import CLASSES, MODELS
from .dataset import load_part
from .metrics import scores
from .models import build, to_layers

K = len(CLASSES)
HOT, REST_SECONDS = 87, 300     # two epochs in a row this hot: rest for 5 minutes
WARM, PAUSE_SECONDS = 84, 4      # already this warm inside an epoch: short pauses, so it does not get that far


@dataclass
class Recipe:
    id: str
    model: str = "small_cnn"
    width: int = 32
    depth: int = 2
    drop: float = 0.2
    pretrained: bool = True        # only for resnet18: start from weights learned on normal photos
    fine: bool = False             # only for resnet18: finer last stage, for a finer heatmap
    size: int = 64
    keep_fails: bool = True
    epochs: int = 15
    batch: int = 256
    lr: float = 2e-3
    weight_decay: float = 1e-2
    schedule: str = "cosine"       # cosine (with warm-up) or flat
    sampling: float = 0.0          # 0 = natural mix, 1 = every class equally often, 0.5 = between
    none_share: float = 1.0        # share of the "none" wafers used in one epoch, other ones every time
    class_weight: float = 0.0      # weight = (1 / class count) ** this number
    loss: str = "ce"               # ce or focal
    gamma: float = 2.0
    smooth: float = 0.0
    flips: bool = False            # 4 quarter turns and mirror
    rotate: bool = False           # any angle, around the middle of the wafer
    noise: float = 0.0             # share of dies whose result is flipped, at random up to this value
    ema: float = 0.0               # average of the weights over time
    amp: bool = True
    seed: int = 0


def gpu_temperature() -> int:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return -1


def augment(x: torch.Tensor, r: Recipe) -> torch.Tensor:
    """x is uint8 (N, S, S). Only changes that keep the label true: turn, mirror and a little die noise.
    The wafer is never moved or zoomed, because an edge defect must stay at the edge."""
    if r.flips:
        k = torch.randint(0, 8, (len(x),), device=x.device)
        out = torch.empty_like(x)
        for j in range(8):
            m = k == j
            if m.any():
                part = torch.rot90(x[m], j % 4, (1, 2))
                out[m] = part.flip(2) if j >= 4 else part
        x = out
    if r.rotate:
        a = torch.rand(len(x), device=x.device) * 2 * math.pi
        c, s, z = a.cos(), a.sin(), torch.zeros_like(a)
        grid = nn.functional.affine_grid(torch.stack([torch.stack([c, -s, z], 1), torch.stack([s, c, z], 1)], 1),
                                         (len(x), 1, *x.shape[1:]), align_corners=False)
        x = nn.functional.grid_sample(x[:, None].float(), grid, mode="nearest", align_corners=False)[:, 0].byte()
    if r.noise:
        level = torch.rand(len(x), 1, 1, device=x.device) * r.noise
        hit = (torch.rand(x.shape, device=x.device) < level) & (x > 0)
        x = torch.where(hit, 3 - x, x)
    return x


def loss_fn(logits, y, weight, r: Recipe):
    ce = nn.functional.cross_entropy(logits, y, weight=weight, label_smoothing=r.smooth, reduction="none")
    if r.loss == "focal":
        p = torch.softmax(logits.detach(), 1).gather(1, y[:, None])[:, 0]
        ce = ce * (1 - p) ** r.gamma
    return ce.sum() / weight[y].sum()


@torch.no_grad()
def predict(net: nn.Module, x: np.ndarray | torch.Tensor, batch: int = 1024, turns: int = 1) -> np.ndarray:
    """Raw scores (logits). turns=8 gives the average over 4 quarter turns and their mirror pictures."""
    net.eval()
    device = next(net.parameters()).device
    out = []
    for i in range(0, len(x), batch):
        b = torch.as_tensor(x[i:i + batch]).to(device)
        total = 0
        for t in range(turns):
            v = torch.rot90(b, t % 4, (1, 2))
            v = v.flip(2) if t >= 4 else v
            with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
                total = total + net(to_layers(v)).float()
        out.append((total / turns).cpu())
    return torch.cat(out).numpy()


def run(r: Recipe, folder: Path = MODELS / "runs", say=print) -> dict:
    """Train the recipe. Returns the validation scores of the best epoch (chosen by validation macro F1)."""
    folder = folder / r.id
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "result.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf-8"))
    (folder / "recipe.json").write_text(json.dumps(asdict(r), indent=2), encoding="utf-8")

    torch.manual_seed(r.seed)
    np.random.seed(r.seed)
    torch.backends.cudnn.benchmark = True
    device = torch.device("cuda")
    train, val = load_part("train", r.size, r.keep_fails), load_part("val", r.size, r.keep_fails)
    x, y = torch.from_numpy(train["x"]).to(device), torch.from_numpy(train["y"]).to(device)
    vx = torch.from_numpy(val["x"]).to(device)

    count = torch.bincount(y, minlength=K).float()
    weight = (count.sum() / count) ** r.class_weight
    weight = weight / (weight * count).sum() * count.sum()
    draw = ((1 / count) ** r.sampling)[y].double().cpu().numpy()
    draw /= draw.sum()

    net = build(r.model, r.width, r.depth, r.drop, r.pretrained, r.fine).to(device)
    average = {k: v.clone() for k, v in net.state_dict().items()} if r.ema else None
    decay = [p for p in net.parameters() if p.ndim > 1]
    rest = [p for p in net.parameters() if p.ndim <= 1]
    opt = torch.optim.AdamW([{"params": decay, "weight_decay": r.weight_decay},
                             {"params": rest, "weight_decay": 0.0}], lr=r.lr, fused=True)
    scaler = torch.amp.GradScaler("cuda", enabled=r.amp)
    none, other = np.flatnonzero(train["y"] == 0), np.flatnonzero(train["y"] != 0)
    n_none = int(len(none) * r.none_share)
    steps = (n_none + len(other)) // r.batch
    total, warm = steps * r.epochs, max(1, steps)

    def rate(step):
        if r.schedule == "flat":
            return 1.0
        return step / warm if step < warm else 0.5 * (1 + math.cos(math.pi * (step - warm) / max(1, total - warm)))

    start, step, best, minutes, history = 0, 0, {"macro_f1": -1.0}, 0.0, []
    last = folder / "last.pt"
    if last.exists():
        s = torch.load(last, map_location=device, weights_only=False)
        net.load_state_dict(s["net"]); opt.load_state_dict(s["opt"]); scaler.load_state_dict(s["scaler"])
        start, step, best, minutes, history, average = s["epoch"], s["step"], s["best"], s["minutes"], s["history"], s["average"]
        say(f"{r.id}: continues at epoch {start + 1}")

    hot = 0
    for epoch in range(start, r.epochs):
        t0 = time.time()
        net.train()
        rng = np.random.default_rng((r.seed, epoch))
        if r.sampling:
            order = rng.choice(len(y), len(y), p=draw)
        else:
            order = rng.permutation(np.concatenate([rng.choice(none, n_none, replace=False), other]))
        order = torch.from_numpy(order).to(device)
        running = torch.zeros((), device=device)
        for b in range(steps):
            idx = order[b * r.batch:(b + 1) * r.batch]
            for g in opt.param_groups:
                g["lr"] = r.lr * rate(step)
            with torch.autocast("cuda", dtype=torch.float16, enabled=r.amp):
                logits = net(to_layers(augment(x[idx], r)))
                loss = loss_fn(logits.float(), y[idx], weight, r)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            scaler.step(opt)
            scaler.update()
            step += 1
            if step % 60 == 0 and gpu_temperature() >= WARM:
                time.sleep(PAUSE_SECONDS)
            running += loss.detach()
            if average is not None:
                d = min(r.ema, (1 + step) / (10 + step))
                for k, v in net.state_dict().items():
                    if v.dtype.is_floating_point:
                        average[k].lerp_(v, 1 - d)
                    else:
                        average[k].copy_(v)

        own = None
        if average is not None:
            own = {k: v.clone() for k, v in net.state_dict().items()}
            net.load_state_dict(average)
        logits = predict(net, vx)
        s = scores(val["y"], logits.argmax(1))
        minutes += (time.time() - t0) / 60
        temp = gpu_temperature()
        history.append({"epoch": epoch + 1, "loss": running.item() / steps, "val_macro_f1": s["macro_f1"],
                        "val_accuracy": s["accuracy"], "temperature": temp})
        say(f"{r.id} epoch {epoch + 1}/{r.epochs} loss {running.item() / steps:.4f} val macro F1 {s['macro_f1']:.4f} "
            f"accuracy {s['accuracy']:.4f} {minutes:.1f} min {temp} C")
        if s["macro_f1"] > best["macro_f1"]:
            best = s | {"epoch": epoch + 1}
            torch.save({"recipe": asdict(r), "state": net.state_dict()}, folder / "best.pt")
            np.save(folder / "val_logits.npy", logits)
        if own is not None:
            net.load_state_dict(own)
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "scaler": scaler.state_dict(), "epoch": epoch + 1,
                    "step": step, "best": best, "minutes": minutes, "history": history, "average": average},
                   folder / "last.tmp")
        (folder / "last.tmp").replace(last)
        hot = hot + 1 if temp >= HOT else 0
        if hot >= 2:
            say(f"{r.id}: GPU stays at {temp} C, rest for 5 minutes")
            time.sleep(REST_SECONDS)
            hot = 0

    result = {"recipe": asdict(r), "best": best, "minutes": minutes, "history": history,
              "parameters": sum(p.numel() for p in net.parameters())}
    done.write_text(json.dumps(result, indent=2), encoding="utf-8")
    last.unlink(missing_ok=True)
    del x, vx, net
    torch.cuda.empty_cache()
    return result
