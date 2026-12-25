"""Figures about the data: one example of each class, class counts, wafer sizes."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, PROCESSED, REPORTS, WaferMaps  # noqa: E402
from wafer.plots import plt, save, show_map  # noqa: E402


def main() -> None:
    with np.load(PROCESSED / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])
    with np.load(PROCESSED / "index.npz") as z:
        label, split = z["label"], z["split"]
    out = REPORTS / "figures"

    rng = np.random.default_rng(7)
    fig, axes = plt.subplots(3, 9, figsize=(16, 6))
    for k, c in enumerate(CLASSES):
        rows = np.flatnonzero((label == k) & (split == "train"))
        for ax, i in zip(axes[:, k], rng.choice(rows, 3, replace=False)):
            show_map(ax, maps[i])
        axes[0, k].set_title(c)
    save(fig, out / "class_examples.png")

    count = np.bincount(label)
    order = np.argsort(count)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.barh([CLASSES[i] for i in order], count[order], color="#2f6f8f", height=0.65)
    for y, i in enumerate(order):
        ax.text(count[i] * 1.08, y, f"{count[i]:,}", va="center")
    ax.set_xscale("log")
    ax.set_xlim(80, 600_000)
    ax.set_xlabel("Wafers after cleaning (each step on the axis is 10 times more)")
    save(fig, out / "class_counts.png")

    dies = np.add.reduceat((maps.cells > 0).astype(np.int64), maps.starts[:-1])
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(dies, bins=np.geomspace(100, 25_000, 45), color="#2f6f8f")
    ax.set_xscale("log")
    ax.set_xticks([100, 300, 1000, 3000, 10_000, 25_000], ["100", "300", "1,000", "3,000", "10,000", "25,000"])
    ax.minorticks_off()
    ax.set_xlabel("Dies on one wafer")
    ax.set_ylabel("Wafers")
    save(fig, out / "wafer_sizes.png")
    print("sizes", len({tuple(s) for s in maps.shapes.tolist()}), "dies median", int(np.median(dies)), dies.min(), dies.max())


if __name__ == "__main__":
    main()
