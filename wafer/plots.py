"""One look for all figures. Orange always means a failed die, in the figures and in the dashboard."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402

GOOD, BAD, INK, BLUE = "#c9d3d8", "#d9480f", "#1f2a30", "#2f6f8f"
MAP_COLOURS = ListedColormap(["#ffffff", GOOD, BAD])
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 11, "text.color": INK, "axes.labelcolor": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8a969c"})


def show_map(ax, m) -> None:
    ax.imshow(m, cmap=MAP_COLOURS, vmin=0, vmax=2, interpolation="nearest", aspect="auto")
    ax.set_box_aspect(1)
    ax.axis("off")


def save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
