"""Whole lots for the dashboard: ask the final model about the other wafers of the test lots.

Only about 70% of the wafers in the test lots are in the test. The others have no label, or they were removed when the
data was cleaned. A lot can only be judged as a whole, so their maps and the answers of the final model are saved here.
They never count in a score, because nobody can say if the answers are right.

It also finds the lots that are in the data again under another number.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import PROCESSED, WaferMaps  # noqa: E402
from wafer.data import is_broken  # noqa: E402
from wafer.dataset import load_index  # noqa: E402
from wafer.inference import WaferModel  # noqa: E402
from wafer.lots import same_wafers  # noqa: E402


def main() -> None:
    index = load_index()
    test = index["split"] == "test"
    lots, done = np.unique(index["lot"][test]), set(index["wafer_id"][test].tolist())
    found = []     # (wafer number, lot, place, map)
    place = {}
    for name, cells in (("labelled.npz", None), ("unlabelled_index.npz", "unlabelled_cells.npy")):
        with np.load(PROCESSED / name) as z:
            part = {k: z[k] for k in ("wafer_id", "lot", "place", "shapes")}
            place |= dict(zip(part["wafer_id"].tolist(), part["place"].tolist()))
            maps = WaferMaps(z["cells"] if cells is None else np.load(PROCESSED / cells, mmap_mode="r"), part["shapes"])
        for i in np.flatnonzero(np.isin(part["lot"], lots)):
            if int(part["wafer_id"][i]) not in done:
                m = np.array(maps[i])
                if not is_broken(m):
                    found.append((int(part["wafer_id"][i]), str(part["lot"][i]), int(part["place"][i]), m))
    found.sort(key=lambda r: r[0])
    print(len(found), "more wafers in", len(lots), "test lots", flush=True)

    model, p = WaferModel(threads=6), []
    for a in range(0, len(found), 64):
        p.append(model.probabilities(model.raw(model.pictures([r[3] for r in found[a:a + 64]]))[0]))
    p = np.concatenate(p)
    np.savez_compressed(PROCESSED / "lot_wafers.npz", wafer_id=np.array([r[0] for r in found]), lot=np.array([r[1] for r in found]),
                        place=np.array([r[2] for r in found], dtype=np.int8), cells=np.concatenate([r[3].ravel() for r in found]),
                        shapes=np.array([r[3].shape for r in found], dtype=np.int32), answer=p.argmax(1).astype(np.int8), confidence=p.max(1))
    print("saved lot_wafers.npz, with a defect pattern:", int((p.argmax(1) > 0).sum()), flush=True)

    with np.load(PROCESSED / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])
    tested = [(str(index["lot"][i]), place[int(index["wafer_id"][i])], maps[i]) for i in np.flatnonzero(test)]
    repeats = same_wafers(tested + [r[1:] for r in found])
    (PROCESSED / "lot_repeats.json").write_text(json.dumps(repeats, indent=0, sort_keys=True), encoding="utf-8", newline="\n")
    print(len(repeats), "lots hold the same wafers as another lot", flush=True)


if __name__ == "__main__":
    main()
