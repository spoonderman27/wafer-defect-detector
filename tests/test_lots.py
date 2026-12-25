"""The rules for whole lots (wafer/lots.py) and for the human check (wafer/inference.py), with small examples that a person can check."""
import numpy as np
import pytest
from scipy.stats import binom, fisher_exact

from conftest import make_disc
from wafer.common import CLASSES
from wafer.inference import ALLOWED_SHARE, choose_limits, limits_for, unsure
from wafer.lots import RARE, chance, change_inside, describe, every_second, same_places, same_wafers


def wafer(places=(), h=20, w=20):
    m = make_disc(h, w)
    for r, c in places:
        m[r, c] = 2
    return m


def test_chance_is_the_same_as_scipy():
    for a, n, b, m in ((0, 9, 13, 13), (3, 10, 4, 15), (5, 5, 1, 20), (0, 4, 0, 6), (12, 12, 13, 13)):
        assert chance(a, n, b, m) == pytest.approx(fisher_exact([[a, n - a], [b, m - b]])[1], rel=1e-6)


def test_same_places_are_counted_and_compared_with_luck():
    shared = [(10, c) for c in range(5, 9)]
    maps = [wafer([*shared, (3 + k, 10)]) for k in range(10)]
    r = same_places(maps)
    assert (r["stacked"], r["most"], r["same_places"]) == (10, 8, 4)
    dies, p = r["places"], 5 / r["places"]
    assert r["same_places_by_luck"] == pytest.approx(dies * binom.sf(7, 10, p), rel=1e-6)


def test_only_the_most_common_map_size_is_stacked():
    r = same_places([wafer([(10, 10)])] * 3 + [wafer([(10, 10)], 24, 20)] * 2)
    assert r["stacked"] == 3 and r["same_places"] == 1


def test_a_change_inside_a_lot_is_found_at_the_right_place():
    r = change_inside(list(range(1, 26)), [False] * 9 + [True] * 16)
    assert r == {"change_after": 9, "before_defects": 0, "before_wafers": 9, "after_defects": 16, "after_wafers": 16}
    assert change_inside([25, *range(1, 25)], [True] + [False] * 9 + [True] * 15) == r       # the order of the list does not matter
    assert change_inside(list(range(1, 26)), [k % 2 == 0 for k in range(25)]) is None
    assert change_inside([1, 2, 3], [True, False, False]) is None


def test_the_part_with_the_defects_is_looked_at_alone():
    spot = [(10, 10), (10, 11), (11, 10)]
    r = describe(list(range(1, 21)), ["none"] * 10 + ["Loc"] * 10, [wafer()] * 10 + [wafer(spot)] * 10)
    assert r["same_places"] == 0                        # over the whole lot, these places fail on only half of the wafers
    assert (r["change_after"], r["part_stacked"], r["part_most"], r["part_same_places"]) == (10, 10, 8, 3)
    assert r["fail_rate"] == pytest.approx(30 / (20 * (wafer() > 0).sum()))


def test_luck_alone_almost_never_gives_a_change():
    rng = np.random.default_rng(0)
    found = sum(change_inside(list(range(1, 26)), list(rng.random(25) < 0.3)) is not None for _ in range(1000))
    assert found <= 25 * RARE * 1000 / 2       # up to 20 places are tried in each lot, so more than 1 of 1,000 is possible


def test_every_second_wafer_is_noticed():
    answers = ["Center" if q % 2 else "none" for q in range(1, 26)]
    assert every_second(list(range(1, 26)), answers, "Center") == {"odd_defects": 13, "odd_wafers": 13, "even_defects": 0, "even_wafers": 12}
    assert every_second(list(range(1, 26)), ["Center"] * 25, "Center") is None


def test_a_lot_without_defects_can_be_described():
    r = describe([1, 2, 3], ["none"] * 3, [wafer()] * 3)
    assert (r["wafers"], r["defects"], r["top_type"], r["same_places"]) == (3, 0, "none", 0)
    assert "change_after" not in r and "odd_wafers" not in r


def test_the_same_wafers_under_another_number_are_found():
    rng = np.random.default_rng(1)

    def lot(wafers):
        maps = [wafer() for _ in range(wafers)]
        for m in maps:
            m[(m > 0) & (rng.random(m.shape) < 0.1)] = 2
        return maps
    a, other = lot(8), lot(8)
    again = [m.copy() for m in a[:6]]          # tested again: two wafers are missing and one die is different
    for m in again:
        m[10, 10] = 3 - m[10, 10]
    everything = [(name, k + 1, m) for name, maps in (("lot9", again), ("lot10", a), ("lot11", other)) for k, m in enumerate(maps)]
    assert same_wafers(everything) == {"lot9": "lot10"}      # the lot with more wafers counts


def test_no_pattern_needs_more_confidence_than_a_defect():
    limits = limits_for(0.12)
    assert limits == {"none": 0.988, "defect": 0.88}
    none, donut = CLASSES.index("none"), CLASSES.index("Donut")
    assert unsure(np.array([none, none, donut, donut]), np.array([0.987, 0.988, 0.879, 0.88]), limits).tolist() == [True, False, True, False]
    assert not unsure(donut, 0.95, limits) and unsure(none, 0.95, limits)


def test_the_limits_send_at_most_5_percent_to_a_person():
    rng = np.random.default_rng(2)
    p = np.full((5000, 9), 0.0)
    sure = 1 - rng.random(5000) ** 60 * 0.5
    p[:, 0] = sure
    p[:, 1] = 1 - sure
    limits = choose_limits(p)
    share = unsure(p.argmax(1), p.max(1), limits).mean()
    assert share <= ALLOWED_SHARE
    stricter = limits_for(round(1 - limits["defect"] - 0.01, 2))
    assert unsure(p.argmax(1), p.max(1), stricter).mean() > ALLOWED_SHARE
    with pytest.raises(ValueError):
        choose_limits(np.full((10, 9), 1 / 9))
