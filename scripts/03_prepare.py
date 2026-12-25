"""Clean the wafers, make the split, write split.csv and save the resized pictures."""
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, PROCESSED, WaferMaps  # noqa: E402
from wafer.data import clean, join_groups, near_copies, split_groups, turn_free_hash  # noqa: E402
from wafer.images import resize_all  # noqa: E402

PICTURES = ((64, True), (64, False), (96, True))


def hash_part(part) -> list[str]:
    maps = WaferMaps(*part)
    return [turn_free_hash(maps[i]) for i in range(len(maps))]


def resize_part(part, size: int, keep_fails: bool) -> np.ndarray:
    return resize_all(WaferMaps(*part), size, keep_fails)


def cut(maps: WaferMaps, n: int = 48) -> list:
    at = np.linspace(0, len(maps), n + 1).astype(int)
    return [(maps.cells[maps.starts[a]:maps.starts[b]], maps.shapes[a:b]) for a, b in zip(at, at[1:])]


def crossing(pairs: np.ndarray, group: np.ndarray) -> int:
    return int((group[pairs[:, 0]] != group[pairs[:, 1]]).sum())


def main() -> None:
    with np.load(PROCESSED / "labelled.npz") as z:
        maps, label = WaferMaps(z["cells"], z["shapes"]), z["label"].astype(np.int64)
        lot, wafer_id = z["lot"], z["wafer_id"]
    keep, hashes, report = clean(maps, label)

    with ProcessPoolExecutor(6) as pool:
        # The groups are made from all labelled wafers, before repeated maps are removed. This is the strict way.
        # A turned or mirrored copy also counts as the same map. Almost identical wafers are joined as well.
        turned = np.concatenate(list(pool.map(hash_part, cut(maps))))
        pairs = near_copies(maps)[:, :2].astype(np.int64)
        only_exact = join_groups(lot, turned)
        group_all = join_groups(lot, turned, pairs)
        rows = np.flatnonzero(keep)
        small = [maps[i] for i in rows]
        maps = WaferMaps(np.concatenate([m.ravel() for m in small]), np.array([m.shape for m in small], dtype=np.int32))
        label, lot, wafer_id, hashes, group = label[rows], lot[rows], wafer_id[rows], hashes[rows], group_all[rows]
        split = split_groups(label, group)

        new_row = np.full(len(keep), -1)
        new_row[rows] = np.arange(len(rows))
        left = new_row[pairs]
        left = left[(left >= 0).all(1)]
        report |= {
            "lots": len(set(lot)), "groups": len(set(group)), "largest_group": int(np.unique(group, return_counts=True)[1].max()),
            "almost_identical_pairs": len(pairs),
            "almost_identical_pairs_in_different_lots": int((lot[left[:, 0]] != lot[left[:, 1]]).sum()),
            "almost_identical_pairs_missed_by_the_exact_rule": crossing(pairs, only_exact),
            "almost_identical_pairs_across_splits": int((split[left[:, 0]] != split[left[:, 1]]).sum()),
            "split": {p: int((split == p).sum()) for p in ("train", "val", "test")},
            "split_per_class": {p: {c: int(((split == p) & (label == k)).sum()) for k, c in enumerate(CLASSES)}
                                for p in ("train", "val", "test")},
        }
        (PROCESSED / "cleaning_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)

        with open(PROCESSED / "split.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["wafer_id", "lot", "group_id", "map_hash", "label", "split"])
            for r in zip(wafer_id, lot, group, hashes, label, split):
                w.writerow([int(r[0]), r[1], f"G{r[2]:05d}", r[3], CLASSES[r[4]], r[5]])
        np.savez(PROCESSED / "index.npz", wafer_id=wafer_id, lot=lot, group=group, label=label.astype(np.int8), split=split)
        np.savez(PROCESSED / "maps.npz", cells=maps.cells, shapes=maps.shapes)
        for size, keep_fails in PICTURES:
            name = f"pictures_{size}{'' if keep_fails else '_nearest'}.npy"
            parts = pool.map(partial(resize_part, size=size, keep_fails=keep_fails), cut(maps))
            np.save(PROCESSED / name, np.concatenate(list(parts)))
            print("saved", name, flush=True)


if __name__ == "__main__":
    main()
