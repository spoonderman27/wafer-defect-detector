import numpy as np

from conftest import make_disc
from wafer.common import WaferMaps
from wafer.data import clean, is_broken, join_groups, map_hash, near_copies, split_groups, turn_free_hash


def pack(items):
    return WaferMaps(np.concatenate([m.ravel() for m in items]), np.array([m.shape for m in items]))


def test_hash_is_same_for_same_map_and_different_for_other_shape():
    a = np.ones((12, 20), np.uint8)
    assert map_hash(a) == map_hash(a.copy())
    assert map_hash(a) != map_hash(np.ones((20, 12), np.uint8))


def test_turn_free_hash_ignores_turning_and_mirroring(disc):
    disc[3, 12] = 2
    assert turn_free_hash(disc) == turn_free_hash(np.rot90(disc)) == turn_free_hash(disc[:, ::-1])
    assert map_hash(disc) != map_hash(np.rot90(disc))


def test_broken_maps_are_found(disc):
    assert is_broken(disc) == ""
    assert is_broken(np.zeros((30, 30), np.uint8)) == "no dies"
    assert is_broken(np.ones((5, 60), np.uint8)) == "too small"
    assert is_broken(np.full((30, 30), 3, np.uint8)) == "unknown die value"


def test_clean_removes_repeats_and_label_conflicts():
    a, b, c = make_disc(), make_disc(), make_disc()
    b[10, 10] = 2
    c[11, 11] = 2
    keep, _, report = clean(pack([a, a, b, b, c]), np.array([0, 0, 1, 2, 3]))
    assert keep.tolist() == [True, False, False, False, True]
    assert report["removed_exact_repeat"] == 1
    assert report["removed_label_conflict"] == 2


def test_lots_with_a_shared_map_are_joined_through_a_third_lot():
    lots = np.array(["a", "a", "b", "b", "c", "d"])
    hashes = np.array(["1", "2", "2", "3", "3", "4"])
    g = join_groups(lots, hashes)
    assert len(set(g[:5])) == 1
    assert g[5] != g[0]


def test_split_keeps_groups_whole_and_has_every_class():
    rng = np.random.default_rng(0)
    group = np.repeat(np.arange(600), 5)
    label = rng.integers(0, 9, len(group))
    split = split_groups(label, group)
    for g in range(600):
        assert len(set(split[group == g])) == 1
    for part in ("train", "val", "test"):
        assert set(label[split == part]) == set(range(9))
    assert 0.6 < (split == "train").mean() < 0.8


def test_almost_identical_wafers_are_found_and_their_lots_joined():
    rng = np.random.default_rng(3)
    a = make_disc()
    a[(a > 0) & (rng.random(a.shape) < 0.3)] = 2
    b, other = a.copy(), make_disc()
    b[15, 14:17] = 3 - b[15, 14:17]
    other[(other > 0) & (rng.random(a.shape) < 0.3)] = 2
    maps = pack([a, b, other])
    pairs = near_copies(maps)
    assert pairs[:, :2].astype(int).tolist() == [[0, 1]]
    g = join_groups(np.array(["x", "y", "z"]), np.array(["1", "2", "3"]), pairs[:, :2].astype(int))
    assert g[0] == g[1] != g[2]
