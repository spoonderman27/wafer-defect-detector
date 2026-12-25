import numpy as np
import pytest

from conftest import make_disc
from wafer.features import FEATURES, wafer_features
from wafer.images import resize_map


def test_resize_keeps_only_the_three_die_values(disc):
    disc[5:9, 12] = 2
    for size in (24, 64, 96):
        out = resize_map(disc, size)
        assert out.shape == (size, size)
        assert set(np.unique(out)) <= {0, 1, 2}


def test_thin_scratch_is_not_lost_when_a_big_map_gets_smaller():
    big = make_disc(200, 200)
    big[40:160, 102] = 2
    assert (resize_map(big, 64, keep_fails=True) == 2).sum() >= 38
    assert (resize_map(big, 64, keep_fails=False) == 2).sum() < 38


def test_features_have_names_and_no_missing_numbers(disc):
    for m in (disc, np.where(disc, 2, 0).astype(np.uint8)):
        f = wafer_features(m)
        assert len(f) == len(FEATURES)
        assert np.isfinite(f).all()


def test_features_do_not_change_much_when_the_wafer_is_turned(disc):
    disc[13:17, 13:17] = 2
    disc[2:5, 14:20] = 2
    assert np.allclose(wafer_features(disc), wafer_features(np.rot90(disc).copy()), atol=0.05)


def test_ring_features_see_centre_and_edge():
    centre, edge = make_disc(), make_disc()
    centre[12:18, 12:18] = 2
    edge[0:2] = np.where(edge[0:2] > 0, 2, 0)
    i = FEATURES.index("centre_minus_edge")
    assert wafer_features(centre)[i] > 0 > wafer_features(edge)[i]


def test_test_set_is_locked():
    from wafer.dataset import load_part
    with pytest.raises(PermissionError):
        load_part("test", 64)
