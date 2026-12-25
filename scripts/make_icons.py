"""Draw the app icons for the Home Screen: a small wafer map with a group of failed dies at the edge."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "app" / "static"
BACK, PASS, FAIL = "#17242b", "#c9d3d8", "#e2561f"
DIES = 13            # dies across the wafer
FAILED = {(0, 8), (1, 9), (1, 10), (2, 9), (2, 10), (2, 11), (3, 10), (3, 11), (4, 11), (4, 12), (5, 12)}
BIG = 2048           # drawn large first, then made smaller, so that the edges are smooth


def icon(size: int, wafer: float = 0.78) -> Image.Image:
    """wafer: share of the icon that the wafer fills. A phone cuts the corners, so the rest stays empty."""
    im = Image.new("RGB", (BIG, BIG), BACK)
    d, step, start = ImageDraw.Draw(im), BIG * wafer / DIES, BIG * (1 - wafer) / 2
    for r in range(DIES):
        for c in range(DIES):
            if (r - 6) ** 2 + (c - 6) ** 2 > 6.45 ** 2:
                continue
            x, y, gap = start + c * step, start + r * step, step * 0.07
            d.rounded_rectangle((x + gap, y + gap, x + step - gap, y + step - gap), step * 0.12, FAIL if (r, c) in FAILED else PASS)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    for size in (180, 192, 512):
        icon(size).save(OUT / f"icon-{size}.png", optimize=True)
        print(f"icon-{size}.png", (OUT / f"icon-{size}.png").stat().st_size, "bytes", file=sys.stdout)
