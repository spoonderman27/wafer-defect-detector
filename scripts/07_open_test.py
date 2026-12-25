"""Phase 5: open the test set ONCE, score the final model and the baseline, write metrics.json.

The script refuses to run a second time. A rerun needs --rerun "reason", and the reason is saved in reports/test_openings.md.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, MODELS, PROCESSED, REPORTS  # noqa: E402
from wafer.dataset import load_index, load_part  # noqa: E402
from wafer.inference import WaferModel  # noqa: E402
from wafer.metrics import bootstrap_macro_f1, scores  # noqa: E402


def write(path: Path, part: dict, answer: np.ndarray, conf: np.ndarray) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["wafer_id", "true", "pred", "confidence"])
        for i, t, a, c in zip(part["wafer_id"], part["y"], answer, conf):
            w.writerow([int(i), CLASSES[t], CLASSES[a], f"{min(c, 1.0):.6f}"])


def rounded(s: dict) -> dict:
    return {"macro_f1": round(s["macro_f1"], 4), "accuracy": round(s["accuracy"], 4),
            "per_class_f1": {c: round(v, 4) for c, v in s["per_class_f1"].items()}}


def main() -> None:
    import lightgbm as lgb

    reason = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--rerun" else ""
    if (REPORTS / "metrics.json").exists() and not reason:
        sys.exit("The test set was already opened. metrics.json exists.")
    model = WaferModel(threads=6)
    test = load_part("test", model.size, open_test=True, reason=reason or "Phase 5: the one planned test of the final model and the baseline")
    logits = np.concatenate([model.raw(test["x"][i:i + 256])[0] for i in range(0, len(test["x"]), 256)])
    p = model.probabilities(logits)
    answer, conf = p.argmax(1), p.max(1)
    s = scores(test["y"], answer)
    low, high = bootstrap_macro_f1(test["y"], answer, test["group"])
    write(REPORTS / "test_predictions.csv", test, answer, conf)
    np.save(PROCESSED / "test_logits.npy", logits)

    booster = lgb.Booster(model_file=str(MODELS / "baseline_lightgbm.txt"))
    bp = booster.predict(np.load(PROCESSED / "features.npy")[test["rows"]])
    b = scores(test["y"], bp.argmax(1))
    write(REPORTS / "test_predictions_baseline.csv", test, bp.argmax(1), bp.max(1))
    b_low, b_high = bootstrap_macro_f1(test["y"], bp.argmax(1), test["group"])

    info = model.settings
    cleaning = json.loads((PROCESSED / "cleaning_report.json").read_text(encoding="utf-8"))
    split = load_index()["split"]
    r, br = rounded(s), rounded(b)
    metrics = {
        "dataset": {"labelled": cleaning["labelled"], "after_cleaning": cleaning["after_cleaning"]},
        "split": {k: int((split == k).sum()) for k in ("train", "val", "test")},
        "baseline": {"name": info["baseline_name"], "test_macro_f1": br["macro_f1"], "test_accuracy": br["accuracy"],
                     "test_macro_f1_ci95": [round(b_low, 4), round(b_high, 4)], "per_class_f1": br["per_class_f1"]},
        "final": {"name": info["name"], "seeds": info["seeds"], "test_macro_f1": r["macro_f1"],
                  "test_macro_f1_ci95": [round(low, 4), round(high, 4)], "test_accuracy": r["accuracy"],
                  "per_class_f1": r["per_class_f1"]},
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
