"""What do the wafers of one lot have in common? The database keeps these numbers for every lot of the test.

They are hints for a person: they say where to ask first, not what the cause is.
"""
from collections import Counter, defaultdict
from collections.abc import Iterable
from functools import lru_cache
from math import comb

import numpy as np

from .common import FAIL
from .data import join_groups

MOST = 0.8          # "on most wafers" means on at least 80% of them
RARE = 0.001        # a hint is only given if luck alone would do this in less than 1 of 1,000 cases
SMALL_PART = 3      # a change inside a lot needs at least 3 wafers before and after it
SAME = 0.75         # two lots hold the same wafers if their maps are this much alike (1: the same dies fail, 0: nothing in common)


@lru_cache(None)
def chance(a: int, n: int, b: int, m: int) -> float:
    """Exact test of Fisher: a of n wafers against b of m. How often would luck alone give a difference like this or larger?"""
    k, ways = a + b, comb(n + m, a + b)
    p = {x: comb(n, x) * comb(m, k - x) / ways for x in range(max(0, k - m), min(n, k) + 1)}
    return sum(v for v in p.values() if v <= p[a] * 1.000001)


def same_places(maps: list[np.ndarray]) -> dict:
    """On how many die places do most wafers fail? "luck" is the number if every wafer had its failed dies at random places."""
    size = Counter(m.shape for m in maps).most_common(1)[0][0]      # a few lots have more than one map size
    use = [m for m in maps if m.shape == size]
    need = int(np.ceil(MOST * len(use)))
    failed, dies = np.sum([m == FAIL for m in use], axis=0), int(np.any([m > 0 for m in use], axis=0).sum())
    p = np.array([1.0])                                             # p[k]: the chance that one place fails on exactly k wafers
    for m in use:
        share = (m == FAIL).sum() / (m > 0).sum()
        p = np.append(p * (1 - share), 0) + np.append(0, p * share)
    return {"stacked": len(use), "most": need, "places": dies, "same_places": int((failed >= need).sum()),
            "same_places_by_luck": float(p[need:].sum() * dies)}


def change_inside(places: list[int], defect: list[bool]) -> dict | None:
    """Is there one place in the lot where the defects start or stop? All places are tried and the clearest one is taken. So over all
    lots, a few hints can still be luck. scripts/09_trust.py counts how many."""
    order = np.argsort(places)
    on, n, best = np.array(defect)[order].astype(int), len(places), (RARE, 0)
    for k in range(SMALL_PART, n - SMALL_PART + 1):
        best = min(best, (chance(int(on[:k].sum()), k, int(on[k:].sum()), n - k), k))
    k = best[1]
    return {"change_after": int(np.sort(places)[k - 1]), "before_defects": int(on[:k].sum()), "before_wafers": k,
            "after_defects": int(on[k:].sum()), "after_wafers": n - k} if k else None


def every_second(places: list[int], answers: list[str], pattern: str) -> dict | None:
    """Is a pattern mostly on odd or mostly on even places? Some tools have two chambers, and every second wafer goes into the same one."""
    odd = [a == pattern for q, a in zip(places, answers) if q % 2]
    even = [a == pattern for q, a in zip(places, answers) if q % 2 == 0]
    if chance(sum(odd), len(odd), sum(even), len(even)) >= RARE:
        return None
    return {"odd_defects": sum(odd), "odd_wafers": len(odd), "even_defects": sum(even), "even_wafers": len(even)}


def same_wafers(wafers: Iterable[tuple[str, int, np.ndarray]]) -> dict[str, str]:
    """Some lots are in the data again under another number, with the same wafers. Maybe the wafers were tested again.
    Gives for every such lot the one that counts: the one with the most wafers, then the lowest number.
    wafers: (lot, place, map). Only wafers at the same place are compared. In the lots of the test, no pair of lots is between
    0.70 and 0.80, so the limit is clear."""
    at, size, alike = defaultdict(list), Counter(), defaultdict(list)
    for lot, place, m in wafers:
        at[place, m.shape].append((lot, m.ravel()))
        size[lot] += 1
    for same in at.values():
        m = np.stack([m for _, m in same])
        f = (m[:, (m > 0).any(0)] == FAIL).astype(np.float32)
        f -= f.mean(1, keepdims=True)
        f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-6)
        likeness = f @ f.T                                          # correlation of the failed dies
        for i, j in zip(*np.nonzero(np.triu(likeness > 0.5, 1))):
            alike[same[i][0], same[j][0]].append(likeness[i, j])
    names = list(size)
    number = {lot: i for i, lot in enumerate(names)}
    pairs = [(number[a], number[b]) for (a, b), v in alike.items() if len(v) >= max(3, min(size[a], size[b]) / 2) and np.median(v) > SAME]
    groups = defaultdict(list)
    for lot, g in zip(names, join_groups(np.array(names), np.array([str(i) for i in range(len(names))]), pairs)):
        groups[g].append(lot)
    return {lot: first for g in groups.values() for first, *others in [sorted(g, key=lambda x: (-size[x], int(x[3:])))] for lot in others}


def bad_part(places: list[int], maps: list[np.ndarray], change: dict) -> dict:
    """The same places again, but only for the wafers on the side of the change that has more defects."""
    after = change["after_defects"] / change["after_wafers"] > change["before_defects"] / change["before_wafers"]
    part = same_places([m for q, m in zip(places, maps) if (q > change["change_after"]) == after])
    return {"part_" + k: part[k] for k in ("stacked", "most", "same_places", "same_places_by_luck")}


def describe(places: list[int], answers: list[str], maps: list[np.ndarray]) -> dict:
    """Everything about one lot in one line of the table "lots"."""
    count = Counter(a for a in answers if a != "none")
    top = min(count, key=lambda c: (-count[c], c), default="none")
    change = change_inside(places, [a != "none" for a in answers])
    return ({"wafers": len(places), "defects": count.total(), "top_type": top} | same_places(maps)
            | {"fail_rate": sum(int((m == FAIL).sum()) for m in maps) / sum(int((m > 0).sum()) for m in maps)}
            | (change | bad_part(places, maps, change) if change else {})
            | ((every_second(places, answers, top) if top != "none" else None) or {}))
