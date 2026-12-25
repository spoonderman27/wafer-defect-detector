"""Turn a wafer map of any size into a square picture. A die is a category, so nothing is blended."""
import numpy as np

from .common import FAIL, WaferMaps


def resize_map(m: np.ndarray, size: int, keep_fails: bool = True) -> np.ndarray:
    """Nearest-neighbour resize. With keep_fails, no failed die is lost when a big map gets smaller."""
    h, w = m.shape
    rows = ((np.arange(size) + 0.5) * h / size).astype(np.int64)
    cols = ((np.arange(size) + 0.5) * w / size).astype(np.int64)
    out = m[np.ix_(rows, cols)].copy()
    if keep_fails and (h > size or w > size):
        r, c = np.nonzero(m == FAIL)
        out[((r + 0.5) * size / h).astype(np.int64), ((c + 0.5) * size / w).astype(np.int64)] = FAIL
    return out


def resize_all(maps: WaferMaps, size: int, keep_fails: bool = True) -> np.ndarray:
    out = np.empty((len(maps), size, size), dtype=np.uint8)
    for i in range(len(maps)):
        out[i] = resize_map(maps[i], size, keep_fails)
    return out
