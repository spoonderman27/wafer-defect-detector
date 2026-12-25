"""Simple, explainable features for the baseline model. They do not change much when the wafer is turned."""
import numpy as np
from scipy import ndimage

from .common import FAIL, OUTSIDE

RINGS = 8
SECTORS = 12
RING_NAMES = [f"ring_{i}" for i in range(RINGS)]
SECTOR_NAMES = [f"edge_sector_sorted_{i}" for i in range(SECTORS)]
OTHER_NAMES = ["fail_rate", "sector_std", "edge_sector_std", "cluster_share", "n_regions_per_100", "big_area_share",
               "big_length", "big_width", "big_elongation", "big_radius_mean", "big_radius_std", "big_fill",
               "big_angle_cover", "second_area_share", "centre_minus_edge"]
FEATURES = RING_NAMES + SECTOR_NAMES + OTHER_NAMES
EIGHT = np.ones((3, 3), dtype=int)


def wafer_features(m: np.ndarray) -> np.ndarray:
    h, w = m.shape
    yy, xx = np.nonzero(m != OUTSIDE)
    fail = m[yy, xx] == FAIL
    y = (yy + 0.5) / h * 2 - 1
    x = (xx + 0.5) / w * 2 - 1
    r = np.minimum(np.hypot(x, y), 0.9999)
    ring = (r * RINGS).astype(int)
    sector = ((np.arctan2(y, x) + np.pi) / (2 * np.pi) * SECTORS).astype(int) % SECTORS

    def rate(bins, count, mask=None):
        b, f = (bins, fail) if mask is None else (bins[mask], fail[mask])
        total = np.bincount(b, minlength=count)
        return np.bincount(b, weights=f, minlength=count) / np.maximum(total, 1)

    rings = rate(ring, RINGS)
    sectors = rate(sector, SECTORS)
    edge = np.sort(rate(sector, SECTORS, r > 0.75))[::-1]
    out = dict(zip(RING_NAMES, rings)) | dict(zip(SECTOR_NAMES, edge)) | dict.fromkeys(OTHER_NAMES, 0.0)
    out["fail_rate"] = fail.mean()
    out["sector_std"] = sectors.std()
    out["edge_sector_std"] = edge.std()
    out["centre_minus_edge"] = rings[:3].mean() - rings[-2:].mean()

    bad = m == FAIL
    if bad.any():
        # A failed die counts as clustered when at least 3 of its 8 neighbours failed too.
        near = ndimage.convolve(bad.astype(np.uint8), EIGHT, mode="constant") - bad
        clustered = bad & (near >= 3)
        out["cluster_share"] = clustered.sum() / bad.sum()
        lab, n = ndimage.label(bad & (near >= 1), structure=EIGHT)
        if n:
            area = np.bincount(lab.ravel())[1:]
            order = np.argsort(area)[::-1]
            dies = len(yy)
            out["n_regions_per_100"] = n / dies * 100
            out["big_area_share"] = area[order[0]] / dies
            out["second_area_share"] = area[order[1]] / dies if n > 1 else 0.0
            by, bx = np.nonzero(lab == order[0] + 1)
            py, px = (by + 0.5) / h * 2 - 1, (bx + 0.5) / w * 2 - 1
            if len(py) > 2:
                ev = np.sqrt(np.maximum(np.linalg.eigvalsh(np.cov(np.stack([px, py]))), 0)) * 4
                out["big_width"], out["big_length"] = ev
                out["big_elongation"] = ev[1] / (ev[0] + 0.02)
            br = np.hypot(px, py)
            out["big_radius_mean"], out["big_radius_std"] = br.mean(), br.std()
            box = (np.ptp(by) + 1) * (np.ptp(bx) + 1)
            out["big_fill"] = len(by) / box
            ang = ((np.arctan2(py, px) + np.pi) / (2 * np.pi) * 24).astype(int) % 24
            out["big_angle_cover"] = len(np.unique(ang)) / 24
    return np.array([out[k] for k in FEATURES], dtype=np.float32)
