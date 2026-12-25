import numpy as np
import pytest
import torch
from sklearn.metrics import f1_score

from wafer.metrics import bootstrap_macro_f1, scores
from wafer.models import build, to_layers
from wafer.train import Recipe, augment


def test_macro_f1_is_the_same_as_scikit_learn():
    rng = np.random.default_rng(1)
    t, p = rng.integers(0, 9, 500), rng.integers(0, 9, 500)
    assert scores(t, p)["macro_f1"] == pytest.approx(f1_score(t, p, average="macro"))


def test_always_none_has_high_accuracy_but_low_macro_f1():
    t = np.array([0] * 90 + list(range(1, 9)) + [1, 2])
    s = scores(t, np.zeros(100, dtype=int))
    assert s["accuracy"] == 0.9
    assert s["macro_f1"] < 0.12


def test_bootstrap_interval_contains_the_score():
    rng = np.random.default_rng(2)
    t = rng.integers(0, 9, 2000)
    p = np.where(rng.random(2000) < 0.8, t, rng.integers(0, 9, 2000))
    lo, hi = bootstrap_macro_f1(t, p, np.arange(2000) // 10, rounds=200)
    assert lo < scores(t, p)["macro_f1"] < hi


def test_augmentation_keeps_the_values_and_the_number_of_failed_dies():
    x = torch.randint(0, 3, (32, 64, 64), dtype=torch.uint8)
    out = augment(x, Recipe(id="t", flips=True))
    assert out.dtype == torch.uint8
    assert ((out == 2).sum((1, 2)) == (x == 2).sum((1, 2))).all()


def test_edge_defect_stays_at_the_edge_after_turning():
    y, x = torch.meshgrid(torch.arange(64), torch.arange(64), indexing="ij")
    r = ((y - 31.5) ** 2 + (x - 31.5) ** 2).sqrt() / 32
    m = torch.where(r < 0.97, torch.where((r > 0.85) & (y < 20), 2, 1), 0).to(torch.uint8)
    out = augment(m.repeat(16, 1, 1), Recipe(id="t", flips=True, rotate=True))
    assert r.repeat(16, 1, 1)[out == 2].min() > 0.8


@pytest.mark.parametrize("name", ["small_cnn", "small_resnet", "resnet18"])
def test_models_give_nine_numbers_at_both_sizes(name):
    net = build(name, width=8, depth=1, pretrained=False).eval()
    for size in (64, 96):
        assert net(to_layers(torch.randint(0, 3, (2, size, size), dtype=torch.uint8))).shape == (2, 9)


def test_finer_last_stage_gives_a_finer_heatmap():
    x = to_layers(torch.randint(0, 3, (2, 64, 64), dtype=torch.uint8))
    sizes = [build("resnet18", pretrained=False, fine=f).eval().features(x).shape[-2:] for f in (False, True)]
    assert [tuple(s) for s in sizes] == [(4, 4), (8, 8)]
