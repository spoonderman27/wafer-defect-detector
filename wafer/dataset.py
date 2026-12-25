"""Load the prepared pictures. The test part is locked: it needs open_test=True, and every opening is written down."""
from datetime import datetime

import numpy as np

from .common import PROCESSED, REPORTS


def load_index() -> dict:
    with np.load(PROCESSED / "index.npz") as z:
        return {k: z[k] for k in z.files}


def load_part(part: str, size: int, keep_fails: bool = True, open_test: bool = False, reason: str = "") -> dict:
    """Pictures and labels of one part of the split: train, val or test."""
    if part not in ("train", "val", "test"):
        raise ValueError(part)
    if part == "test":
        if not open_test:
            raise PermissionError("The test set is locked. It is opened once, in Phase 5.")
        REPORTS.mkdir(exist_ok=True)
        with open(REPORTS / "test_openings.md", "a", encoding="utf-8") as f:
            f.write(f"- {datetime.now():%Y-%m-%d %H:%M} {reason}\n")
    index = load_index()
    rows = np.flatnonzero(index["split"] == part)
    pictures = np.load(PROCESSED / f"pictures_{size}{'' if keep_fails else '_nearest'}.npy", mmap_mode="r")
    return {"x": np.asarray(pictures[rows]), "y": index["label"][rows].astype(np.int64),
            "wafer_id": index["wafer_id"][rows], "group": index["group"][rows], "rows": rows}
