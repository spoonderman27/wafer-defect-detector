"""Two simple models to compare with: always "none", and LightGBM on hand-made features. Validation only."""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import MODELS, PROCESSED, REPORTS, WaferMaps  # noqa: E402
from wafer.features import FEATURES, wafer_features  # noqa: E402
from wafer.metrics import scores  # noqa: E402

SETTINGS = [
    ("plain", {}, None),
    ("class weights", {}, "balanced"),
    ("class weights, softer", {}, "root"),
    ("softer weights, smaller trees", {"num_leaves": 15, "min_child_samples": 40}, "root"),
]


def work(part: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    maps = WaferMaps(*part)
    return np.stack([wafer_features(maps[i]) for i in range(len(maps))])


def all_features() -> np.ndarray:
    target = PROCESSED / "features.npy"
    if target.exists():
        return np.load(target)
    with np.load(PROCESSED / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])
    cuts = np.linspace(0, len(maps), 61).astype(int)
    parts = [(maps.cells[maps.starts[a]:maps.starts[b]], maps.shapes[a:b]) for a, b in zip(cuts, cuts[1:])]
    with ProcessPoolExecutor(6) as pool:
        out = np.concatenate(list(pool.map(work, parts)))
    np.save(target, out)
    return out


def main() -> None:
    import lightgbm as lgb

    t0 = time.time()
    x = all_features()
    print(f"features {x.shape} {time.time() - t0:.0f} s", flush=True)
    with np.load(PROCESSED / "index.npz") as z:
        y, split = z["label"].astype(np.int64), z["split"]
    tr, va = split == "train", split == "val"
    results = [{"name": "always none"} | scores(y[va], np.zeros(va.sum(), dtype=np.int64))]
    best = None
    for name, extra, weight in SETTINGS:
        t0 = time.time()
        w = None
        if weight:
            w = (tr.sum() / np.bincount(y[tr]))[y[tr]] ** (1.0 if weight == "balanced" else 0.5)
        params = {"objective": "multiclass", "num_class": 9, "learning_rate": 0.05, "num_leaves": 31,
                  "min_child_samples": 20, "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1,
                  "seed": 0, "num_threads": 6, "verbosity": -1} | extra
        model = lgb.train(params, lgb.Dataset(x[tr], y[tr], weight=w, feature_name=FEATURES), 2000,
                          valid_sets=[lgb.Dataset(x[va], y[va])],
                          callbacks=[lgb.early_stopping(60, verbose=False)])
        s = scores(y[va], model.predict(x[va]).argmax(1))
        results.append({"name": f"LightGBM, {name}", "trees": model.best_iteration,
                        "minutes": (time.time() - t0) / 60} | s)
        print(results[-1]["name"], f"macro F1 {s['macro_f1']:.4f} accuracy {s['accuracy']:.4f}", flush=True)
        if best is None or s["macro_f1"] > best[0]:
            best = (s["macro_f1"], results[-1]["name"])
            MODELS.mkdir(exist_ok=True)
            model.save_model(MODELS / "baseline_lightgbm.txt", num_iteration=model.best_iteration)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "baseline_validation.json").write_text(
        json.dumps({"chosen": best[1], "results": results}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
