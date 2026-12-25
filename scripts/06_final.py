"""Phase 5, before the test: train the chosen recipe with 3 seeds, choose by a fixed rule, calibrate, export ONNX.

The rule was written down before the test set was opened. Only training and validation data are used here.
"""
import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, MODELS, REPORTS  # noqa: E402
from wafer.dataset import load_part  # noqa: E402
from wafer.inference import MISSED_WEIGHT, choose_limits, softmax, to_input, unsure  # noqa: E402
from wafer.metrics import scores  # noqa: E402
from wafer.models import build  # noqa: E402
from wafer.train import Recipe, run  # noqa: E402

SEEDS = (0, 1, 2)
VERSION = "1.1"          # 1.0: first final model. 1.1: the same weights, but two limits for the human check


class Average(nn.Module):
    """Average of the raw scores of several networks. The second output shows which area gave evidence for each class:
    the last layer is one weight for each feature, so weight x feature map is exact and needs no extra method."""

    def __init__(self, nets):
        super().__init__()
        self.nets = nn.ModuleList(nets)

    def forward(self, wafer):
        logits, evidence = 0, 0
        for net in self.nets:
            f = net.features(wafer)
            w = net.head[-1].weight
            logits = logits + net.head(f)
            evidence = evidence + torch.einsum("kc,nchw->nkhw", w, f)
        return logits / len(self.nets), evidence / len(self.nets)


def load_nets(states: list, r: Recipe) -> list[nn.Module]:
    nets = []
    for s in states:
        net = build(r.model, r.width, r.depth, r.drop, pretrained=False, fine=r.fine)
        net.load_state_dict(s)
        nets.append(net.eval())
    return nets


def calibration_error(p: np.ndarray, y: np.ndarray, bins: int = 15) -> float:
    conf, right = p.max(1), p.argmax(1) == y
    b = np.minimum((conf * bins).astype(int), bins - 1)
    return float(sum(abs(conf[b == k].mean() - right[b == k].mean()) * (b == k).mean() for k in np.unique(b)))


def best_temperature(logits: np.ndarray, y: np.ndarray) -> float:
    grid = np.exp(np.linspace(np.log(0.3), np.log(5), 300))
    loss = [-np.log(softmax(logits / t)[np.arange(len(y)), y] + 1e-12).mean() for t in grid]
    return float(grid[int(np.argmin(loss))])


def main() -> None:
    base = Recipe(**json.loads((Path(__file__).parent / "final_recipe.json").read_text(encoding="utf-8")))
    say = lambda t: print(t, flush=True)  # noqa: E731
    results = [run(replace(base, id=f"FINAL_s{s}", seed=s), say=say) for s in SEEDS]
    val = load_part("val", base.size, base.keep_fails)
    logits = [np.load(MODELS / "runs" / f"FINAL_s{s}" / "val_logits.npy") for s in SEEDS]
    one = [scores(val["y"], z.argmax(1))["macro_f1"] for z in logits]
    average = np.mean(logits, axis=0)
    together = scores(val["y"], average.argmax(1))["macro_f1"]
    best = int(np.argmax(one))
    use = list(SEEDS) if together >= one[best] + 0.003 else [SEEDS[best]]
    say(f"validation macro F1: seeds {[round(v, 4) for v in one]}, average {together:.4f}, used seeds {use}")

    states = [torch.load(MODELS / "runs" / f"FINAL_s{s}" / "best.pt", map_location="cpu", weights_only=True)["state"] for s in use]
    chosen = average if len(use) > 1 else logits[best]
    t = best_temperature(chosen, val["y"])
    p = softmax(chosen / t)
    limits = choose_limits(p)
    s = scores(val["y"], p.argmax(1))
    baseline = json.loads((REPORTS / "baseline_validation.json").read_text(encoding="utf-8"))
    b = next(r for r in baseline["results"] if r["name"] == baseline["chosen"])
    info = {"name": "", "version": VERSION, "date": f"{date.today()}", "recipe": base.__dict__, "size": base.size, "seeds": list(SEEDS),
            "used_seeds": use, "val_macro_f1_each_seed": one, "val_macro_f1_average": together,
            "val_macro_f1": s["macro_f1"], "val_accuracy": s["accuracy"], "temperature": t,
            "val_calibration_error_before": calibration_error(softmax(chosen), val["y"]),
            "val_calibration_error_after": calibration_error(p, val["y"]), "check_limits": limits,
            "missed_weight": MISSED_WEIGHT, "val_share_to_person": float(unsure(p.argmax(1), p.max(1), limits).mean()), "baseline_name": b["name"],
            "baseline_val_macro_f1": b["macro_f1"], "baseline_val_accuracy": b["accuracy"], "classes": CLASSES,
            "train_minutes": [r["minutes"] for r in results]}
    kind = {"small_cnn": "small CNN", "small_resnet": "small ResNet", "resnet18": "ResNet18"}[base.model]
    info["name"] = (f"Average of 3 {kind}s" if len(use) > 1 else kind[0].upper() + kind[1:]) + f", {base.size} px"
    torch.save({"recipe": base.__dict__, "states": states, "temperature": t, "check_limits": limits}, MODELS / "best.pt")

    net = Average(load_nets(states, base)).eval()
    example = torch.from_numpy(to_input(val["x"][:2]))
    torch.onnx.export(net, (example,), str(MODELS / "best.onnx"), input_names=["wafer"], output_names=["logits", "evidence"],
                      dynamic_shapes={"wafer": {0: torch.export.Dim("n", min=1)}}, dynamo=True, external_data=False)
    (MODELS / "final.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    say(json.dumps({k: v for k, v in info.items() if k not in ("recipe", "classes")}, indent=2))

    import onnxruntime as ort
    session = ort.InferenceSession(str(MODELS / "best.onnx"), providers=["CPUExecutionProvider"])
    x = to_input(val["x"][:2000])
    a = np.concatenate([session.run(["logits"], {"wafer": x[i:i + 200]})[0] for i in range(0, 2000, 200)])
    with torch.no_grad():
        c = np.concatenate([net(torch.from_numpy(x[i:i + 200]))[0].numpy() for i in range(0, 2000, 200)])
    say(f"ONNX against PyTorch on 2,000 wafers: largest difference {np.abs(a - c).max():.6f}, "
        f"same answer {(a.argmax(1) == c.argmax(1)).mean():.2%}")


if __name__ == "__main__":
    main()
