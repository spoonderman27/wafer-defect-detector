"""Run the recipes in experiments.json one after another. Finished runs are skipped, stopped runs continue.

python scripts/05_experiments.py            run everything that is not finished
python scripts/05_experiments.py E07 E08    run only these
python scripts/05_experiments.py --table    only write reports/experiments.csv
"""
import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import MODELS, REPORTS, ROOT  # noqa: E402

COLUMNS = ["id", "date", "change", "params", "epochs", "minutes", "val_macro_f1", "val_accuracy", "kept", "why"]


def write_table(items: list[dict]) -> None:
    """One row for each finished run. "kept" and "why" are written by hand in experiments.json after looking at the result."""
    with open(REPORTS / "experiments.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        for item in items:
            path = MODELS / "runs" / item["recipe"]["id"] / "result.json"
            if not path.exists():
                continue
            r = json.loads(path.read_text(encoding="utf-8"))
            settings = {k: v for k, v in item["recipe"].items() if k != "id"}
            w.writerow({"id": item["recipe"]["id"], "date": f"{date.fromtimestamp(path.stat().st_mtime)}", "change": item["change"],
                        "params": json.dumps(settings), "epochs": len(r["history"]), "minutes": f"{r['minutes']:.1f}",
                        "val_macro_f1": f"{r['best']['macro_f1']:.4f}", "val_accuracy": f"{r['best']['accuracy']:.4f}",
                        "kept": item.get("kept", ""), "why": item.get("why", "")})


def main() -> None:
    items = json.loads((ROOT / "scripts" / "experiments.json").read_text(encoding="utf-8"))
    wanted = [a for a in sys.argv[1:] if a != "--table"]
    if "--table" not in sys.argv:
        from wafer.train import Recipe, run
        for item in items:
            if wanted and item["recipe"]["id"] not in wanted:
                continue
            best = run(Recipe(**item["recipe"]), say=lambda t: print(t, flush=True))["best"]
            print(f"DONE {item['recipe']['id']} macro F1 {best['macro_f1']:.4f} at epoch {best['epoch']}", flush=True)
    write_table(items)


if __name__ == "__main__":
    main()
