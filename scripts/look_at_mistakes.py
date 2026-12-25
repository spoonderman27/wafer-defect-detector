"""Show the validation mistakes of one experiment: python scripts/look_at_mistakes.py E05"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, MODELS, PROCESSED, REPORTS, WaferMaps  # noqa: E402
from wafer.dataset import load_index  # noqa: E402
from wafer.inference import softmax  # noqa: E402
from wafer.metrics import confusion, f1_per_class  # noqa: E402
from wafer.plots import plt, save, show_map  # noqa: E402


def main(run: str) -> None:
    index = load_index()
    rows = np.flatnonzero(index["split"] == "val")
    y = index["label"][rows].astype(int)
    p = softmax(np.load(MODELS / "runs" / run / "val_logits.npy"))
    answer = p.argmax(1)
    cm = confusion(y, answer)
    print("label".ljust(10), *[c[:7].rjust(8) for c in CLASSES], "F1".rjust(7))
    for c, row, f in zip(CLASSES, cm, f1_per_class(cm)):
        print(c.ljust(10), *[str(v).rjust(8) for v in row], f"{f:.3f}".rjust(7))
    print("macro F1", round(f1_per_class(cm).mean(), 4))

    with np.load(PROCESSED / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])
    wrong = np.flatnonzero(y != answer)
    sure = wrong[np.argsort(-p[wrong, answer[wrong]])][:40]
    fig, axes = plt.subplots(5, 8, figsize=(16, 11.5))
    for ax, i in zip(axes.ravel(), sure):
        show_map(ax, maps[rows[i]])
        ax.set_title(f"label {CLASSES[y[i]]}\nanswer {CLASSES[answer[i]]} {p[i, answer[i]]:.0%}", fontsize=9)
    save(fig, REPORTS / "figures" / f"validation_mistakes_{run}.png")


if __name__ == "__main__":
    main(sys.argv[1])
