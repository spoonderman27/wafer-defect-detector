"""Checks of the saved results: the split file, the metrics and the SQL questions."""
import csv
import importlib.util
import json
import sqlite3
import sys
from collections import Counter

import numpy as np
import pytest

from conftest import ROOT
from wafer.common import WaferMaps
from wafer.data import near_copies
from wafer.dataset import load_index


def test_split_file_has_no_group_lot_or_map_in_two_parts():
    path = ROOT / "data" / "processed" / "split.csv"
    if not path.is_file():
        pytest.skip("split.csv is not built yet")
    seen = {"group_id": {}, "lot": {}, "map_hash": {}}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for k, d in seen.items():
                assert d.setdefault(r[k], r["split"]) == r["split"]


def test_no_test_wafer_has_an_almost_identical_map_in_training_or_validation():
    folder = ROOT / "data" / "processed"
    if not (folder / "maps.npz").is_file():
        pytest.skip("the maps are not built yet")
    with np.load(folder / "maps.npz") as z:
        maps = WaferMaps(z["cells"], z["shapes"])
    pairs = near_copies(maps)[:, :2].astype(int)
    split = load_index()["split"]
    assert len(pairs) > 1000                                  # the search does find the known copies
    assert (split[pairs[:, 0]] == split[pairs[:, 1]]).all()


def test_all_sql_questions_give_rows():
    if not (ROOT / "wafer.db").is_file():
        pytest.skip("wafer.db is not built yet")
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_queries import questions
    con = sqlite3.connect(f"{(ROOT / 'wafer.db').as_uri()}?mode=ro", uri=True)
    assert len(questions()) == 10
    for title, sql in questions():
        assert con.execute(sql).fetchall(), title
    con.close()


def test_ideas_have_all_fields_and_different_sources():
    ideas = json.loads((ROOT / "app" / "ideas.json").read_text(encoding="utf-8"))["ideas"]
    assert 12 <= len(ideas) <= 15
    assert all(all(str(v).strip() for v in i.values()) for i in ideas)
    assert len({i["source"] for i in ideas}) == len(ideas)


def test_power_bi_files_give_the_same_scores_as_metrics():
    """The same calculation as the DAX measures in docs/power_bi_guide.md."""
    folder = ROOT / "exports" / "powerbi"
    if not (folder / "fact_predictions.csv").is_file():
        pytest.skip("the Power BI files are not built yet")
    read = lambda name: list(csv.DictReader(open(folder / name, encoding="utf-8-sig")))  # noqa: E731
    facts, types = read("fact_predictions.csv"), read("dim_defect_type.csv")
    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))["final"]
    assert len({r["wafer_id"] for r in facts}) == len(facts)
    assert {r["lot"] for r in facts} == {r["lot"] for r in read("dim_lot.csv")}
    assert {r["band_id"] for r in facts} <= {r["band_id"] for r in read("dim_confidence_band.csv")}
    f1 = {}
    for t in types:
        answers = [r for r in facts if r["answer_id"] == t["defect_id"]]
        labels = sum(r["label_id"] == t["defect_id"] for r in facts)
        f1[t["defect_type"]] = 2 * sum(int(r["is_right"]) for r in answers) / (len(answers) + labels)
        assert f1[t["defect_type"]] == pytest.approx(metrics["per_class_f1"][t["defect_type"]], abs=1e-4)
    assert sum(f1.values()) / len(f1) == pytest.approx(metrics["test_macro_f1"], abs=1e-4)

    def add(column):
        return sum(int(r[column]) for r in facts)
    defects = sum(r["answer_id"] != "0" for r in facts)
    guide = (ROOT / "docs" / "power_bi_guide.md").read_text(encoding="utf-8")
    for name, value in (("Wafers", f"{len(facts):,}"), ("With a defect", f"{defects:,}"), ("Defect share", f"{defects / len(facts):.1%}"),
                        ("Need a check", f"{add('needs_check'):,}"), ("Same as label", f"{add('is_right') / len(facts):.1%}"),
                        ("Die yield", f"{1 - add('failed_dies') / add('dies'):.1%}"), ("Macro F1", f"{sum(f1.values()) / len(f1):.3f}")):
        assert f"| {name} | {value} |" in guide, name


def test_lots_are_the_same_in_power_bi_and_dashboard():
    folder = ROOT / "exports" / "powerbi"
    if not (folder / "dim_lot.csv").is_file() or not (ROOT / "wafer.db").is_file():
        pytest.skip("the database or the Power BI files are not built yet")
    from app.main import lot_table
    read = lambda name: list(csv.DictReader(open(folder / name, encoding="utf-8-sig")))  # noqa: E731
    lots, facts = read("dim_lot.csv"), read("fact_predictions.csv")
    for r in lots:
        assert int(r["wafers"]) >= int(r["test_wafers"]) and (r["repeat_of"] == "" or r["in_chart"] == "0")
    assert {r["lot"]: int(r["test_wafers"]) for r in lots} == Counter(r["lot"] for r in facts)
    page = lot_table(10)
    chart = {r["lot"]: r for r in lots if r["in_chart"] == "1"}
    assert set(chart) == {r["lot"] for r in page["lots"]}
    for r in page["lots"]:
        c = chart[r["lot"]]
        assert (int(c["defects"]), int(c["above_limit"])) == (r["defects"], r["unusual"]) and float(c["upper_limit"]) == pytest.approx(r["upper"], abs=1e-4)
    guide = (ROOT / "docs" / "power_bi_guide.md").read_text(encoding="utf-8")
    assert f"| Average share | {page['average']:.1%} |" in guide
    assert f"| Lots above the limit | {sum(r['unusual'] for r in page['lots'])} |" in guide


def test_the_test_set_is_locked():
    from wafer.dataset import load_part
    with pytest.raises(PermissionError):
        load_part("test", 64)
