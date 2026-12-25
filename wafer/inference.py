"""Use the finished model on the CPU with ONNX Runtime. This is the part that the dashboard needs. No PyTorch here."""
import json
from pathlib import Path

import numpy as np

from .common import CLASSES, MODELS
from .images import resize_map


def softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def to_input(picture: np.ndarray) -> np.ndarray:
    """uint8 pictures (N, S, S) -> two on/off layers: die present, die failed."""
    return np.stack([picture > 0, picture == 2], axis=1).astype(np.float32)


MISSED_WEIGHT = 10       # one missed defect counts as much as 10 other mistakes
ALLOWED_SHARE = 0.05     # at most this share of the wafers may go to a person


def limits_for(cost: float) -> dict:
    """Two limits for the human check. A check pays off if the chance of a mistake x its cost is larger than the cost of
    the check. A missed defect costs 10, a false alarm or a wrong name costs 1. So "no pattern" needs more confidence."""
    return {"none": round(1 - cost / MISSED_WEIGHT, 4), "defect": round(1 - cost, 4)}


def unsure(answer, confidence, limits: dict):
    """Does a person check? answer: the number of the class (0 is "none"). Works for one wafer and for many."""
    return confidence < np.where(np.equal(answer, 0), limits["none"], limits["defect"])


def choose_limits(p: np.ndarray) -> dict:
    """The strictest limits (cost in steps of 0.01) that send at most 5% of these wafers to a person."""
    for k in range(1, 100):
        limits = limits_for(k / 100)
        if unsure(p.argmax(1), p.max(1), limits).mean() <= ALLOWED_SHARE:
            return limits
    raise ValueError(f"the model is unsure about more than {ALLOWED_SHARE:.0%} of the wafers with every limit")


class WaferModel:
    def __init__(self, folder: Path = MODELS, threads: int = 4):
        import onnxruntime as ort

        self.settings = json.loads((folder / "final.json").read_text(encoding="utf-8"))
        self.size = int(self.settings["size"])
        self.temperature = float(self.settings["temperature"])
        self.check_limits = self.settings["check_limits"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(folder / "best.onnx"), options, providers=["CPUExecutionProvider"])

    def pictures(self, maps) -> np.ndarray:
        return np.stack([resize_map(m, self.size) for m in maps])

    def raw(self, pictures: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Raw scores (N, 9) and the evidence maps (N, 9, h, w)."""
        return tuple(self.session.run(["logits", "evidence"], {"wafer": to_input(pictures)}))

    def probabilities(self, logits: np.ndarray) -> np.ndarray:
        return softmax(logits / self.temperature)

    def explain(self, m: np.ndarray) -> dict:
        """Answer, confidence for all classes, and where the model looked for the answer (0 to 1)."""
        logits, evidence = self.raw(self.pictures([m]))
        p = self.probabilities(logits)[0]
        k = int(p.argmax())
        heat = np.maximum(evidence[0, k] - np.median(evidence[0, k]), 0)
        heat = heat / heat.max() if heat.max() > 0 else heat
        return {"answer": CLASSES[k], "confidence": float(p[k]), "needs_check": bool(unsure(k, p[k], self.check_limits)),
                "probabilities": {c: float(v) for c, v in zip(CLASSES, p)}, "heat": heat.round(3).tolist()}
