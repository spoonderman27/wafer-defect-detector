"""Names, folders and small helpers that every part of the project uses."""
import hashlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
MODELS = ROOT / "models"
REPORTS = ROOT / "reports"

# The order is fixed. The class number is the position in this list.
CLASSES = ["none", "Center", "Donut", "Edge-Loc", "Edge-Ring", "Loc", "Near-full", "Random", "Scratch"]

# Values in a wafer map
OUTSIDE, PASS, FAIL = 0, 1, 2


def file_hash(path: Path) -> str:
    """SHA-256 of a file: a fingerprint. Another file has another fingerprint."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class WaferMaps:
    """All maps in one flat array. maps[i] gives map i with its own height and width."""

    def __init__(self, cells: np.ndarray, shapes: np.ndarray):
        self.cells = cells
        self.shapes = shapes
        sizes = shapes[:, 0].astype(np.int64) * shapes[:, 1]
        self.starts = np.concatenate([[0], np.cumsum(sizes)])

    def __len__(self) -> int:
        return len(self.shapes)

    def __getitem__(self, i: int) -> np.ndarray:
        return self.cells[self.starts[i]:self.starts[i + 1]].reshape(self.shapes[i])
