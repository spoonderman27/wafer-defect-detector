"""Cleaning, grouping and splitting. The rules are small functions so that tests can check them."""
import hashlib

import numpy as np

from .common import CLASSES, FAIL, OUTSIDE, WaferMaps


def map_hash(m: np.ndarray) -> str:
    """Same text for the same map. The size is part of the hash."""
    h = hashlib.sha256(np.asarray(m.shape, dtype=np.int32).tobytes())
    h.update(np.ascontiguousarray(m, dtype=np.uint8).tobytes())
    return h.hexdigest()[:20]


def turn_free_hash(m: np.ndarray) -> str:
    """Same text for a map and all its rotated and mirrored copies."""
    return min(map_hash(np.rot90(x, k)) for x in (m, m[:, ::-1]) for k in range(4))


def is_broken(m: np.ndarray, min_side: int = 10, min_dies: int = 100) -> str:
    """Return the reason why a map is not usable, or an empty text."""
    if m.ndim != 2:
        return "not two-dimensional"
    if m.size and m.max() > FAIL:
        return "unknown die value"
    dies = int((m != OUTSIDE).sum())
    if dies == 0:
        return "no dies"
    if min(m.shape) < min_side or dies < min_dies:
        return "too small"
    return ""


def clean(maps: WaferMaps, label: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Decide which wafers stay. Returns (keep mask, hash per wafer, report)."""
    hashes = np.array([map_hash(maps[i]) for i in range(len(maps))])
    reasons = np.array([is_broken(maps[i]) for i in range(len(maps))])
    keep = reasons == ""
    broken = {r: int((reasons == r).sum()) for r in sorted(set(reasons)) if r}

    _, inverse, size = np.unique(hashes, return_inverse=True, return_counts=True)
    conflict = np.zeros(len(size), dtype=bool)
    first_label = np.full(len(size), -1)
    for i, g in enumerate(inverse):
        if first_label[g] == -1:
            first_label[g] = label[i]
        elif first_label[g] != label[i]:
            conflict[g] = True
    in_conflict = conflict[inverse]

    seen: set[int] = set()
    repeat = np.zeros(len(label), dtype=bool)
    for i, g in enumerate(inverse):
        if not keep[i] or in_conflict[i]:
            continue
        repeat[i] = g in seen
        seen.add(g)

    report = {
        "labelled": len(label),
        "broken": broken,
        "maps_that_appear_more_than_once": int((size > 1).sum()),
        "removed_label_conflict": int((keep & in_conflict).sum()),
        "label_conflict_maps": int(conflict.sum()),
        "removed_exact_repeat": int(repeat.sum()),
        "removed_exact_repeat_per_class": {c: int((repeat & (label == k)).sum()) for k, c in enumerate(CLASSES)},
    }
    keep = keep & ~in_conflict & ~repeat
    report["after_cleaning"] = int(keep.sum())
    return keep, hashes, report


def join_groups(lots: np.ndarray, hashes: np.ndarray, pairs=()) -> np.ndarray:
    """Wafers of one lot are one group. Lots that share an identical map are joined, also through a third lot.
    pairs holds (row, row) of wafers that are almost the same. Their lots are joined too."""
    parent: dict[str, str] = {}

    def root(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(x: str, y: str) -> None:
        a, b = root(x), root(y)
        if a != b:
            parent[max(a, b)] = min(a, b)

    for lot, h in zip(lots, hashes):
        join("L" + lot, "H" + h)
    for a, b in pairs:
        join("L" + lots[a], "L" + lots[b])
    roots = [root("L" + lot) for lot in lots]
    number = {r: i for i, r in enumerate(dict.fromkeys(roots))}
    return np.array([number[r] for r in roots])


def split_groups(label: np.ndarray, group: np.ndarray, seed: int = 42, parts: int = 20) -> np.ndarray:
    """Cut into 20 parts with a similar class mix, whole groups only: 14 train, 3 validation, 3 test.
    A group that is larger than one part goes to train, so that it cannot dominate validation or test."""
    from sklearn.model_selection import StratifiedGroupKFold

    out = np.full(len(label), "train", dtype="<U5")
    _, inverse, size = np.unique(group, return_inverse=True, return_counts=True)
    rows = np.flatnonzero(size[inverse] <= len(label) / parts)
    folds = StratifiedGroupKFold(n_splits=parts, shuffle=True, random_state=seed)
    for k, (_, idx) in enumerate(folds.split(rows, label[rows], group[rows])):
        out[rows[idx]] = "test" if k < 3 else "val" if k < 6 else "train"
    return out


def near_copies(maps: WaferMaps, limit: float = 0.90) -> np.ndarray:
    """Pairs of wafers with the same size and almost the same failed dies.

    The similarity is the correlation of the two fail patterns (1 = the same). Some pairs look like
    one wafer that is stored under two lot names, others only have a very similar pattern. Returns rows of (first, second, similarity).
    """
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    key = maps.shapes[:, 0].astype(np.int64) * 10_000 + maps.shapes[:, 1]
    out = [np.empty((0, 3))]
    for k in np.unique(key):
        idx = np.flatnonzero(key == k)
        if len(idx) < 2:
            continue
        flat = torch.from_numpy(np.stack([maps[i].ravel() for i in idx])).to(device)
        fail, dies = (flat == FAIL).float(), (flat != OUTSIDE).sum(1).float()
        n_fail = fail.sum(1)
        p = n_fail / dies
        spread = (p * (1 - p) * dies).sqrt()
        for a in range(0, len(idx), 2048):
            both = fail[a:a + 2048] @ fail.T
            n = torch.minimum(dies[a:a + 2048, None], dies[None])
            similar = (both - n_fail[a:a + 2048, None] * n_fail[None] / n) / (spread[a:a + 2048, None] * spread[None] + 1e-6)
            r, c = (similar >= limit).nonzero(as_tuple=True)
            keep = r + a < c
            r, c = r[keep], c[keep]
            out.append(np.stack([idx[(r + a).cpu().numpy()], idx[c.cpu().numpy()], similar[r, c].cpu().numpy()], 1))
    return np.concatenate(out)
