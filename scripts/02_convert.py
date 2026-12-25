"""Read LSWMD.pkl once and save compact copies: the wafers with a label, and the wafers without one.

The file is an old pandas pickle. A pickle can run code when it is opened, so this script
only accepts a small list of harmless classes (see SafeUnpickler) and nothing else.
It runs as its own process, so the memory is given back when it ends.
"""
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wafer.common import CLASSES, PROCESSED, RAW  # noqa: E402

EXPECTED_ROWS = 811_457
EXPECTED = {"none": 147_431, "Edge-Ring": 9_680, "Edge-Loc": 5_189, "Center": 4_294, "Loc": 3_593,
            "Scratch": 1_193, "Random": 866, "Donut": 555, "Near-full": 149}


class Stub:
    """Stands in for old pandas classes. It only keeps the saved state."""

    def __init__(self, *args, **kwargs):
        self.args = args

    def __setstate__(self, state):
        self.state = state


def new_stub(cls, *args, **kwargs):
    return Stub(cls, *args)


class SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module.startswith("pandas"):
            if name in ("_new_Index", "_unpickle_block", "new_block"):
                return new_stub
            return type(name, (Stub,), {})
        if module in ("numpy.core.multiarray", "numpy._core.multiarray") and name in ("_reconstruct", "scalar"):
            import numpy._core.multiarray as m
            return getattr(m, name)
        if module == "numpy" and name in ("ndarray", "dtype"):
            return getattr(np, name)
        if (module, name) in (("__builtin__", "slice"), ("builtins", "slice")):
            return slice
        if (module, name) == ("copy_reg", "_reconstructor"):
            return lambda cls, base, state: cls()
        if (module, name) in (("__builtin__", "object"), ("builtins", "object")):
            return object
        raise pickle.UnpicklingError(f"class not allowed: {module}.{name}")


def find_arrays(obj, seen=None, depth=0):
    """Yield every numpy array in the nested pickle state."""
    seen = set() if seen is None else seen
    if id(obj) in seen or depth > 12:
        return
    seen.add(id(obj))
    if isinstance(obj, np.ndarray):
        yield obj
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            yield from find_arrays(x, seen, depth + 1)
    elif isinstance(obj, dict):
        for x in obj.values():
            yield from find_arrays(x, seen, depth + 1)
    elif isinstance(obj, Stub):
        yield from find_arrays(getattr(obj, "args", None), seen, depth + 1)
        yield from find_arrays(getattr(obj, "state", None), seen, depth + 1)


def cell_text(cell) -> str:
    """The labels are stored as [['Center']] or as an empty list."""
    a = np.asarray(cell, dtype=object).ravel()
    return str(a[0]) if a.size else ""


def main() -> None:
    with open(RAW / "LSWMD.pkl", "rb") as f:
        frame = SafeUnpickler(f, encoding="latin1").load()

    columns = {}
    for a in find_arrays(frame):
        if a.dtype != object:
            if a.shape == (2, EXPECTED_ROWS):     # dieSize and waferIndex
                columns["place"] = a[1].astype(np.int8)     # the place of the wafer in its lot, 1 to 25
            continue
        rows = a if a.ndim == 2 else a[None]
        if rows.shape[-1] != EXPECTED_ROWS:
            continue
        for row in rows:
            first = row[0]
            if isinstance(first, np.ndarray) and first.ndim == 2 and first.size > 20:
                columns["map"] = row
            elif isinstance(first, str) and first.startswith("lot"):
                columns["lot"] = row
            else:
                values = Counter(cell_text(row[i]) for i in range(0, EXPECTED_ROWS, 50))
                if "Training" in values or "Test" in values:
                    columns["official"] = row
                elif "none" in values:
                    columns["label"] = row
    print("columns found:", sorted(columns), flush=True)
    missing = {"map", "lot", "label", "place"} - set(columns)
    if missing:
        sys.exit(f"could not find the columns {missing}")

    labels = np.array([cell_text(c) for c in columns["label"]])
    keep = np.flatnonzero(labels != "")
    counts = Counter(labels[keep].tolist())
    print("rows", len(labels), "labelled", len(keep), dict(counts), flush=True)
    if len(labels) != EXPECTED_ROWS or dict(counts) != EXPECTED:
        sys.exit("the counts differ from the known ones, stop and find out why")

    lots, places = np.array([str(x) for x in columns["lot"]]), columns["place"]
    if places.min() < 1 or places.max() > 25 or len(set(zip(lots.tolist(), places.tolist()))) != EXPECTED_ROWS:
        sys.exit("two wafers have the same place in one lot, or a place is not between 1 and 25")

    maps = [np.asarray(columns["map"][i], dtype=np.uint8) for i in keep]
    shapes = np.array([m.shape for m in maps], dtype=np.int32)
    official = [cell_text(columns["official"][i]) if "official" in columns else "" for i in keep]
    PROCESSED.mkdir(parents=True, exist_ok=True)
    np.savez(
        PROCESSED / "labelled.npz",
        cells=np.concatenate([m.ravel() for m in maps]),
        shapes=shapes,
        wafer_id=keep.astype(np.int64),
        lot=lots[keep],
        place=places[keep],
        label=np.array([CLASSES.index(x) for x in labels[keep]], dtype=np.int8),
        official=np.array(official),
    )
    (PROCESSED / "raw_counts.json").write_text(
        json.dumps({"rows": len(labels), "labelled": len(keep), "per_class": dict(counts)}, indent=2), encoding="utf-8")
    print("saved", PROCESSED / "labelled.npz", flush=True)
    del maps

    # The wafers without a label are needed for whole lots. One long array on the disk, because all together they are 1.7 GB.
    rest = np.flatnonzero(labels == "")
    shapes = np.array([columns["map"][i].shape for i in rest], dtype=np.int32)
    ends = np.cumsum(shapes[:, 0].astype(np.int64) * shapes[:, 1])
    cells = np.lib.format.open_memmap(PROCESSED / "unlabelled_cells.npy", mode="w+", dtype=np.uint8, shape=(int(ends[-1]),))
    for k, i in enumerate(rest):
        cells[ends[k] - shapes[k, 0] * shapes[k, 1]:ends[k]] = np.asarray(columns["map"][i], dtype=np.uint8).ravel()
        columns["map"][i] = None
    cells.flush()
    np.savez(PROCESSED / "unlabelled_index.npz", wafer_id=rest.astype(np.int64), lot=lots[rest], place=places[rest], shapes=shapes)
    print("saved", len(rest), "wafers without a label", flush=True)


if __name__ == "__main__":
    main()
