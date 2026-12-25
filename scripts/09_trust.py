"""Phase 6: can we trust the model? Uses the saved test answers and the validation wafers. Nothing is trained or changed."""
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, FAIL, MODELS, PASS, PROCESSED, REPORTS, WaferMaps  # noqa: E402
from wafer.data import near_copies  # noqa: E402
from wafer.dataset import load_index  # noqa: E402
from wafer.images import resize_map  # noqa: E402
from wafer.inference import WaferModel, limits_for, softmax, unsure  # noqa: E402
from wafer.lots import change_inside  # noqa: E402
from wafer.metrics import bootstrap_gain, confusion, scores  # noqa: E402
from wafer.plots import BLUE, INK, plt, save, show_map  # noqa: E402

FIGURES = REPORTS / "figures"
COSTS = (0.08, 0.09, 0.10, 0.12, 0.15, 0.20, 0.30, 0.45, 0.70)      # points of the chart "What if a person checks more?"
FIRST_LIMIT = 0.97     # the first version had one limit for all answers. Only to say what the new limits changed, nothing is chosen with it
LIMITS = [
    "It knows only 8 defect patterns. A new kind of defect gets one of these names, or “no pattern”.",
    "It was tested only on this public dataset. Other products, tools or factories need a new test first.",
    "Near-full has only 21 wafers in the test, so its score can change much by luck.",
    "Only wafers with a label are used. The share of defects here is not the defect rate of a factory.",
    "Some wafer sizes have only one kind of defect in this dataset, so the size may help the model a little.",
    "The heatmap is a rough hint with 8 x 8 cells. For a ring it often marks only one part of the ring, and for Near-full it says nothing.",
    "It shows a pattern, not a cause. An engineer must find the cause.",
]


def raw(model: WaferModel, x: np.ndarray) -> np.ndarray:
    return np.concatenate([model.raw(x[i:i + 256])[0] for i in range(0, len(x), 256)])


def reliability_bins(p: np.ndarray, y: np.ndarray, bins: int = 10) -> tuple[list[dict], float]:
    conf, right = p.max(1), p.argmax(1) == y
    b = np.minimum((conf * bins).astype(int), bins - 1)
    out = [{"confidence": float(conf[b == k].mean()), "accuracy": float(right[b == k].mean()), "wafers": int((b == k).sum())}
           for k in np.unique(b) if (b == k).sum() >= 20]
    return out, float(sum(abs(conf[b == k].mean() - right[b == k].mean()) * (b == k).mean() for k in np.unique(b)))


def fast(model: WaferModel, x: np.ndarray) -> np.ndarray:
    """Raw scores. The same network as the ONNX file (06_final.py proves it), but on the graphics card if there is one."""
    import torch
    from wafer.models import build, to_layers

    if not torch.cuda.is_available():
        return raw(model, x)
    saved = torch.load(MODELS / "best.pt", map_location="cpu", weights_only=True)
    r = saved["recipe"]
    nets = []
    for state in saved["states"]:
        net = build(r["model"], r["width"], r["depth"], r["drop"], pretrained=False, fine=r["fine"])
        net.load_state_dict(state)
        nets.append(net.eval().cuda())
    with torch.no_grad():
        return np.concatenate([(sum(net(to_layers(torch.from_numpy(x[i:i + 512]).cuda())) for net in nets) / len(nets)).cpu().numpy()
                               for i in range(0, len(x), 512)])


def stress(model: WaferModel, maps: WaferMaps, index: dict) -> list[dict]:
    """All validation wafers. The change is made on the real map, die by die, before the resize."""
    rows = np.flatnonzero(index["split"] == "val")
    y = index["label"][rows].astype(int)
    rng = np.random.default_rng(0)

    def score(change) -> float:
        pictures = np.stack([resize_map(change(maps[i]), model.size) for i in rows])
        return scores(y, fast(model, pictures).argmax(1))["macro_f1"]

    def noise(share):
        return lambda m: np.where((m > 0) & (rng.random(m.shape) < share), 3 - m, m).astype(np.uint8)

    def moved(m):
        out = m.copy()
        out[m > 0] = rng.permutation(m[m > 0])
        return out

    return [
        {"name": "Normal wafers", "macro_f1": score(lambda m: m), "meaning": "The starting point for the other tests."},
        {"name": "All failed dies removed", "macro_f1": score(lambda m: np.where(m == FAIL, PASS, m).astype(np.uint8)),
         "meaning": "Without failed dies it always says “no pattern”. That is right: it does not invent a defect."},
        {"name": "Failed dies moved to random places", "macro_f1": score(moved),
         "meaning": "The number of failed dies and the wafer size stay, the pattern is gone. A low score is good: the model needs the pattern."},
        {"name": "Wafer turned by 90 degrees", "macro_f1": score(lambda m: np.rot90(m).copy()), "meaning": "Should stay close to the starting point."},
        {"name": "2% of the dies changed at random", "macro_f1": score(noise(0.02)), "meaning": "A little test noise."},
        {"name": "5% of the dies changed at random", "macro_f1": score(noise(0.05)), "meaning": "Strong noise. Shows how fast the score falls."},
    ]


def two_patterns(model: WaferModel, maps: WaferMaps, index: dict, wafers: int = 1000) -> dict:
    """Put the failed dies of two validation wafers with different patterns on one wafer. Is the model still sure?"""
    kinds = [CLASSES.index(c) for c in ("Center", "Edge-Loc", "Edge-Ring", "Loc", "Scratch")]
    rows = np.flatnonzero((index["split"] == "val") & np.isin(index["label"], kinds))
    label, rng, made, names = index["label"], np.random.default_rng(0), [], []
    for i in rng.permutation(rows):
        others = rows[(maps.shapes[rows] == maps.shapes[i]).all(1) & (label[rows] != label[i])]
        if len(others) and len(made) < wafers:
            j = rng.choice(others)
            a, b = maps[i], maps[j]
            made.append(resize_map(np.where((a > 0) & (b > 0), np.maximum(a, b), a), model.size))
            names.append((label[i], label[j]))
    p = model.probabilities(fast(model, np.stack(made)))
    answer = p.argmax(1)
    one_of_them, sure = (answer[:, None] == np.array(names)).any(1), ~unsure(answer, p.max(1), model.check_limits)
    return {"wafers": len(made), "names_one_of_them": float(one_of_them.mean()), "nobody_checks": float(sure.mean()),
            "sure_right": float((sure & one_of_them).mean()), "sure_wrong": float((sure & ~one_of_them).mean())}


def heat_test(model: WaferModel, maps: WaferMaps, index: dict, wafers: int = 300) -> dict:
    """Make all dies good in the 10% of the wafer that the heatmap marks most. If the heatmap is right, the confidence must fall
    much more than after the same change at random places. Validation wafers with a right defect answer."""
    rng, first, answers, changed = np.random.default_rng(0), [], [], {"hottest": [], "random": []}
    for i in rng.permutation(np.flatnonzero((index["split"] == "val") & (index["label"] > 0))):
        m = maps[i]
        out = model.explain(m)
        if out["answer"] != CLASSES[index["label"][i]] or len(first) == wafers:
            continue
        heat, dies = np.array(out["heat"]), np.flatnonzero(m > 0)
        r, c = np.unravel_index(dies, m.shape)
        size = [heat.shape[0] / m.shape[0], heat.shape[1] / m.shape[1]]
        at = heat[((r + 0.5) * size[0]).astype(int), ((c + 0.5) * size[1]).astype(int)] + rng.random(len(dies)) * 1e-6
        for name, some in (("hottest", dies[np.argsort(-at)[:len(dies) // 10]]), ("random", rng.choice(dies, len(dies) // 10, replace=False))):
            new = m.copy()
            new.flat[some] = PASS
            changed[name].append(resize_map(new, model.size))
        first.append(out["confidence"])
        answers.append(index["label"][i])
    after = {k: float(model.probabilities(fast(model, np.stack(v)))[np.arange(len(answers)), answers].mean()) for k, v in changed.items()}
    return {"wafers": len(first), "before": float(np.mean(first))} | after


def label_agreement(index: dict) -> dict:
    """Some maps are in the dataset twice, in two lots, each with its own label. How often are the two labels different?
    Only lots of the training and validation part."""
    part = dict(zip(index["lot"].tolist(), index["split"].tolist()))
    with np.load(PROCESSED / "labelled.npz") as z:
        maps, label, lot = WaferMaps(z["cells"], z["shapes"]), z["label"].astype(int), z["lot"].tolist()
    same = {}
    for i in range(len(lot)):
        if part.get(lot[i]) in ("train", "val"):
            same.setdefault((*maps.shapes[i], hashlib.sha256(maps[i].tobytes()).digest()), []).append(i)
    pairs = [(label[a], label[b]) for v in same.values() for a in v for b in v if a < b and lot[a] != lot[b]]
    defect = [(a, b) for a, b in pairs if a or b]
    return {"pairs": len(pairs), "with_defect": len(defect), "different": int(sum(a != b for a, b in defect))}


def change_by_luck(runs: int = 200) -> dict:
    """In how many lots do the defects start or stop at one place? And in how many, if the wafers of every lot are mixed at random?"""
    with np.load(PROCESSED / "labelled.npz") as z:
        place = dict(zip(z["wafer_id"].tolist(), z["place"].tolist()))
    index, lots = load_index(), {}
    lot_of = dict(zip(index["wafer_id"].tolist(), index["lot"].tolist()))
    with open(REPORTS / "test_predictions.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lots.setdefault(lot_of[int(r["wafer_id"])], []).append((place[int(r["wafer_id"])], r["pred"] != "none"))
    with np.load(PROCESSED / "lot_wafers.npz") as z:
        for lot, q, a in zip(z["lot"].tolist(), z["place"].tolist(), z["answer"].tolist()):
            lots.setdefault(lot, []).append((q, a > 0))
    repeats = json.loads((PROCESSED / "lot_repeats.json").read_text(encoding="utf-8"))
    defects = [np.array([d for _, d in sorted(wafers)]) for lot, wafers in lots.items() if lot not in repeats and len(wafers) >= 10]
    count = lambda mix: sum(change_inside(range(1, len(d) + 1), mix(d)) is not None for d in defects)      # noqa: E731
    rng = np.random.default_rng(0)
    return {"lots": count(lambda d: d), "by_luck": float(np.mean([count(rng.permutation) for _ in range(runs)])), "runs": runs}


def after_test(maps: WaferMaps, index: dict, rows: np.ndarray, y: np.ndarray, answer: np.ndarray, conf: np.ndarray, person: np.ndarray) -> dict:
    """Extra questions about the saved test answers, asked after the test (some by a reviewer). They change no model and no main score."""
    with open(REPORTS / "test_predictions_baseline.csv", encoding="utf-8") as f:
        base = np.array([CLASSES.index(r["pred"]) for r in csv.DictReader(f)])
    group = index["group"][rows]
    low, high = bootstrap_gain(y, answer, base, group)

    def part(mask) -> dict:
        return {"wafers": int(mask.sum()), "macro_f1": scores(y[mask], answer[mask])["macro_f1"],
                "baseline_macro_f1": scores(y[mask], base[mask])["macro_f1"]}

    # Keep only the first wafer of each chain of almost identical maps
    pairs = near_copies(WaferMaps(np.concatenate([maps[i].ravel() for i in rows]), maps.shapes[rows]))[:, :2].astype(int)
    first, old = np.arange(len(rows)), None
    while not np.array_equal(first, old):
        old = first.copy()
        for a, b in pairs:
            first[a] = first[b] = min(first[a], first[b])
    # Map sizes where at least 95% of the training wafers have one and the same defect label
    size = maps.shapes[:, 0].astype(np.int64) * 10_000 + maps.shapes[:, 1]
    train = index["split"] == "train"
    telling = []
    for s in np.unique(size[rows]):
        n = np.bincount(index["label"][train & (size == s)], minlength=len(CLASSES))
        if n.sum() >= 20 and n[1:].max() >= 0.95 * n.sum():
            telling.append(s)
    is_defect = answer != 0
    return {"gain": {"macro_f1": scores(y, answer)["macro_f1"] - scores(y, base)["macro_f1"], "ci95": [low, high]},
            "one_of_each_near_copy": part(first == np.arange(len(rows))),
            "without_telling_sizes": part(~np.isin(size[rows], telling)),
            "rest_same_as_label": {"defects": float((answer == y)[~person & (y != 0)].mean())}
            | {c: float((answer == y)[~person & (y == k)].mean()) for k, c in enumerate(CLASSES)},
            "defect_answers": {"confidence": float(conf[is_defect].mean()), "right": float((answer == y)[is_defect].mean())}}


def heat_figure(model: WaferModel, maps: WaferMaps, index: dict) -> list[dict]:
    """One right test wafer of each class. Also measures how much of the heat lies near failed dies."""
    with open(REPORTS / "test_predictions.csv", encoding="utf-8") as f:
        answers = {int(r["wafer_id"]): r["pred"] for r in csv.DictReader(f)}
    fig, axes = plt.subplots(2, 9, figsize=(16, 4.4))
    rng = np.random.default_rng(3)
    notes = []
    for k, c in enumerate(CLASSES):
        rows = [i for i in np.flatnonzero((index["split"] == "test") & (index["label"] == k)) if answers[int(index["wafer_id"][i])] == c]
        near, everywhere = [], []
        for n, i in enumerate(rng.choice(rows, min(20, len(rows)), replace=False)):
            m = maps[i]
            heat = np.array(model.explain(m)["heat"])
            r = ((np.arange(m.shape[0]) + 0.5) * heat.shape[0] / m.shape[0]).astype(int)
            q = ((np.arange(m.shape[1]) + 0.5) * heat.shape[1] / m.shape[1]).astype(int)
            big = heat[np.ix_(r, q)]
            hot = (big >= 0.5) & (m > 0)
            if hot.any():
                near.append((m[hot] == FAIL).mean())
                everywhere.append((m[m > 0] == FAIL).mean())
            if n == 0:
                show_map(axes[0, k], m)
                axes[0, k].set_title(c)
                axes[1, k].imshow(np.where(m > 0, big, np.nan), cmap="Blues", vmin=0, vmax=1, aspect="auto")
                axes[1, k].set_box_aspect(1)
                axes[1, k].axis("off")
        notes.append({"class": c, "failed_share_in_hot_area": float(np.mean(near)), "failed_share_everywhere": float(np.mean(everywhere))})
    save(fig, FIGURES / "where_the_model_looks.png")
    return notes


def check_part(model: WaferModel, index: dict, y: np.ndarray, answer: np.ndarray, conf: np.ndarray, person: np.ndarray) -> dict:
    """The two limits for the human check: what they do on the test, and what other limits would do on validation wafers."""
    limits, wrong, rest = model.check_limits, answer != y, scores(y[~person], answer[~person])
    val = index["label"][index["split"] == "val"].astype(int)
    seed = model.settings["used_seeds"][0]
    p = model.probabilities(np.load(MODELS / "runs" / f"FINAL_s{seed}" / "val_logits.npy"))
    a, curve = p.argmax(1), []
    for cost in COSTS:
        at = limits_for(cost)
        seen = unsure(a, p.max(1), at)
        curve.append({"cost": cost, **at, "share": float(seen.mean()), "missed": int(((val > 0) & (a == 0) & ~seen).sum()),
                      "false_alarms": int(((val == 0) & (a > 0) & ~seen).sum()), "chosen": at == limits})
    with np.load(PROCESSED / "lot_wafers.npz") as z:
        extra = unsure(z["answer"], z["confidence"], limits)
    missed, false_alarm = (y != 0) & (answer == 0), (y == 0) & (answer != 0)
    old = conf < FIRST_LIMIT
    return {"limits": limits, "missed_weight": model.settings["missed_weight"], "val_share": model.settings["val_share_to_person"],
            "test_share": float(person.mean()), "test_wafers_to_person": int(person.sum()), "test_accuracy_rest": rest["accuracy"],
            "test_macro_f1_rest": rest["macro_f1"], "test_errors_caught": float((person & wrong).sum() / wrong.sum()),
            "test_errors_left": int((~person & wrong).sum()), "defects": int((y != 0).sum()), "missed": int(missed.sum()),
            "missed_unseen": int((missed & ~person).sum()), "normal": int((y == 0).sum()), "false_alarms": int(false_alarm.sum()),
            "first_version": {"limit": FIRST_LIMIT, "share": float(old.mean()), "missed_unseen": int((missed & ~old).sum()), "errors_left": int((wrong & ~old).sum()),
                              "accuracy_rest": float(1 - wrong[~old].mean())},
            "curve": curve, "curve_wafers": len(val), "curve_defects": int((val > 0).sum()), "extra_share": float(extra.mean())}

def how_fast(model: WaferModel, maps: WaferMaps, index: dict) -> dict:
    """Only on the processor. The middle of 7 passes counts, because a warm laptop is slower."""
    rows = np.flatnonzero(index["split"] == "val")[:1024]
    x = np.load(PROCESSED / f"pictures_{model.size}.npy", mmap_mode="r")[rows]
    fast = WaferModel(threads=4)
    fast.raw(x[:64])

    def middle(work) -> float:
        times = []
        for _ in range(7):
            time.sleep(1)
            t0 = time.perf_counter()
            work()
            times.append(time.perf_counter() - t0)
        return float(np.median(times))

    many = middle(lambda: [fast.raw(x[i:i + 64]) for i in range(0, len(x), 64)])
    one = middle(lambda: [fast.explain(maps[rows[k]]) for k in range(20)])
    now, before = round(len(x) / many), REPORTS / "dashboard_quality.json"       # the slowest and the fastest measurement so far stay in the file
    old = json.loads(before.read_text(encoding="utf-8"))["speed"] if before.is_file() else {}
    return {"wafers_per_second": now, "lowest": min(now, old.get("lowest", now)), "highest": max(now, old.get("highest", now)),
            "threads": 4, "batch": 64, "milliseconds_for_one": round(one / 20 * 1000, 1)}


def main() -> None:
    if not (PROCESSED / "test_logits.npy").is_file():
        sys.exit("data/processed/test_logits.npy is missing. 07_open_test.py writes it. See README.md, \"How to build everything again\".")
    model = WaferModel(threads=6)
    index = load_index()
    metrics = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    rows = np.flatnonzero(index["split"] == "test")
    y = index["label"][rows].astype(int)
    logits = np.load(PROCESSED / "test_logits.npy")     # saved when the test was opened; only the heatmaps run the model again
    before, p = softmax(logits), model.probabilities(logits)
    answer, conf = p.argmax(1), p.max(1)
    with np.load(PROCESSED / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])

    cm = confusion(y, answer)
    fig, ax = plt.subplots(figsize=(8, 6.6))
    share = cm / cm.sum(1, keepdims=True)
    ax.imshow(share ** 0.6, cmap="Blues", vmin=0, vmax=1.15)
    for i in range(9):
        for j in range(9):
            if cm[i, j]:
                ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", color="white" if share[i, j] > 0.4 else INK, fontsize=10)
    ax.set_xticks(range(9), CLASSES, rotation=45, ha="right")
    ax.set_yticks(range(9), CLASSES)
    ax.set_xlabel("Answer of the model")
    ax.set_ylabel("Label in the dataset")
    save(fig, FIGURES / "confusion_matrix.png")

    bins, error = reliability_bins(p, y)
    _, error_before = reliability_bins(before, y)
    fig, ax = plt.subplots(figsize=(5.2, 4.8))
    ax.plot([0, 1], [0, 1], "--", color="#52636c", lw=1.3)
    ax.plot([b["confidence"] for b in bins], [b["accuracy"] for b in bins], "o-", color=BLUE, lw=2)
    ax.set_xlabel("Confidence of the model")
    ax.set_ylabel("How often it is right (test)")
    ax.grid(color="#d5dde1", lw=0.8)
    ax.set_xlim(0.2, 1.02)
    ax.set_ylim(0.2, 1.02)
    save(fig, FIGURES / "reliability.png")

    wrong = np.flatnonzero(answer != y)
    worst = wrong[np.argsort(-conf[wrong], kind="stable")][:24]
    fig, axes = plt.subplots(3, 8, figsize=(16, 7))
    for ax, i in zip(axes.ravel(), worst):
        show_map(ax, maps[rows[i]])
        ax.set_title(f"label {CLASSES[y[i]]}\nanswer {CLASSES[answer[i]]} {conf[i]:.0%}", fontsize=9)
    save(fig, FIGURES / "worst_mistakes.png")

    person = unsure(answer, conf, model.check_limits)
    check = check_part(model, index, y, answer, conf, person)

    top = model.check_limits["defect"]
    middle = (conf >= 0.6) & (conf < top)
    too_sure = (f"Between 60% and {top:.0%} confidence it is too sure: here it is right in {(answer == y)[middle].mean():.0%} of the wafers, "
                f"but its average confidence is {conf[middle].mean():.0%}. These wafers go to a person.")
    tests = stress(model, maps, index)
    extra = after_test(maps, index, rows, y, answer, conf, person)
    heat = heat_figure(model, maps, index)
    two, hot, twice = two_patterns(model, maps, index), heat_test(model, maps, index), label_agreement(index)
    limits = [
        f"It gives one answer for each wafer. We put two patterns on one wafer {two['wafers']:,} times. In {two['sure_right']:.0%} of them it was sure about one of the two, and in {two['sure_wrong']:.0%} it was sure about a name that is not on the wafer. Nobody would check these wafers.",
        f"Labels are often a matter of opinion. {twice['pairs']:,} maps are in the data twice, in two lots. In {twice['with_defect']} of these pairs at least one label is a defect, and in {twice['different']} of them "
        f"({twice['different'] / twice['with_defect']:.0%}) the two labels are different. So no model can reach a score of 1 here.", *LIMITS]

    speed = how_fast(model, maps, index)

    dummy = scores(y, np.zeros_like(y))
    quality = {
        "scores": {"dummy": {"macro_f1": dummy["macro_f1"], "accuracy": dummy["accuracy"]},
                   "baseline": {"name": metrics["baseline"]["name"], "macro_f1": metrics["baseline"]["test_macro_f1"],
                                "accuracy": metrics["baseline"]["test_accuracy"], "per_class_f1": metrics["baseline"]["per_class_f1"]},
                   "final": {"name": metrics["final"]["name"], "macro_f1": metrics["final"]["test_macro_f1"],
                             "ci95": metrics["final"]["test_macro_f1_ci95"], "accuracy": metrics["final"]["test_accuracy"],
                             "per_class_f1": metrics["final"]["per_class_f1"]}},
        "confusion": cm.tolist(), "calibration": {"before": error_before, "after": error, "bins": bins},
        "check": check, "stress": tests, "heat": heat, "heat_test": hot, "two_patterns": two, "label_agreement": twice, "lot_change": change_by_luck(), "after_test": extra, "speed": speed,
        "limits": [too_sure, *limits]}
    (REPORTS / "dashboard_quality.json").write_text(json.dumps(quality, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in quality.items() if k not in ("confusion", "limits")}, indent=1))


if __name__ == "__main__":
    main()
