"""Scores. Macro F1 is the plain average of the F1 score of the 9 classes."""
import numpy as np

from .common import CLASSES

K = len(CLASSES)


def confusion(true, pred) -> np.ndarray:
    """Rows are the label, columns are the answer of the model."""
    return np.bincount(np.asarray(true) * K + np.asarray(pred), minlength=K * K).reshape(K, K)


def f1_per_class(cm: np.ndarray) -> np.ndarray:
    tp = np.diag(cm).astype(float)
    total = cm.sum(0) + cm.sum(1)
    return np.divide(2 * tp, total, out=np.zeros(K), where=total > 0)


def scores(true, pred) -> dict:
    cm = confusion(true, pred)
    per = f1_per_class(cm)
    return {"macro_f1": float(per.mean()), "accuracy": float(np.trace(cm) / cm.sum()),
            "per_class_f1": {c: float(v) for c, v in zip(CLASSES, per)}}


def bootstrap_macro_f1(true, pred, group, rounds: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% interval. Whole groups are drawn again, because wafers of one group look alike."""
    true, pred = np.asarray(true), np.asarray(pred)
    _, g = np.unique(group, return_inverse=True)
    n = g.max() + 1
    cell = np.zeros((n, K * K), dtype=np.int32)
    np.add.at(cell, (g, true * K + pred), 1)
    rng = np.random.default_rng(seed)
    out = np.empty(rounds)
    for b in range(rounds):
        weight = np.bincount(rng.integers(0, n, n), minlength=n)
        out[b] = f1_per_class((weight @ cell).reshape(K, K)).mean()
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))


def bootstrap_gain(true, pred, other, group, rounds: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% interval of the difference in macro F1 (pred minus other). Both models get the same drawn groups."""
    _, g = np.unique(group, return_inverse=True)
    n = g.max() + 1
    cells = []
    for answer in (pred, other):
        cell = np.zeros((n, K * K), dtype=np.int32)
        np.add.at(cell, (g, np.asarray(true) * K + np.asarray(answer)), 1)
        cells.append(cell)
    rng = np.random.default_rng(seed)
    out = np.empty(rounds)
    for b in range(rounds):
        weight = np.bincount(rng.integers(0, n, n), minlength=n)
        a, c = (f1_per_class((weight @ cell).reshape(K, K)).mean() for cell in cells)
        out[b] = a - c
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))
