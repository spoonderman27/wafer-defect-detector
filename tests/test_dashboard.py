"""Tests of the finished dashboard with the real database and the real model."""
import base64
import csv
import json
from collections import Counter

import numpy as np
import pytest

from conftest import ROOT, make_disc

if not (ROOT / "wafer.db").is_file() or not (ROOT / "models" / "best.onnx").is_file():
    pytest.skip("wafer.db or the model is not built yet", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import AGAIN, DECISIONS, app, query  # noqa: E402
from wafer.common import CLASSES  # noqa: E402


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as change:       # the checks of these tests go into their own file
        change.setenv("WAFER_CHECKS", str(tmp_path_factory.mktemp("checks") / "checks.db"))
        with TestClient(app, base_url="http://127.0.0.1") as c:
            yield c


def body(m):
    return {"rows": m.shape[0], "cols": m.shape[1], "cells": base64.b64encode(m.tobytes()).decode()}


def test_first_page_and_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert "<html" in client.get("/").text


def test_a_strange_website_name_gets_no_answer(client):
    assert client.get("/api/health", headers={"Host": "example.com"}).status_code == 400
    assert client.get("/api/health", headers={"Host": "localhost:8765"}).status_code == 200


def test_the_answers_come_from_the_model_file_on_the_disk(client):
    final = json.loads((ROOT / "models" / "final.json").read_text(encoding="utf-8"))
    about = client.get("/api/about").json()
    assert (about["version"], about["limits"]) == (final["version"], final["check_limits"])
    r = client.get("/api/selftest?wafers=10").json()
    assert r["wafers"] == r["same"] == 10


def test_overview_numbers_are_the_same_as_metrics(client):
    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))
    total = client.get("/api/summary").json()["total"]
    assert total["wafers"] == metrics["split"]["test"]
    assert total["right"] / total["wafers"] == pytest.approx(metrics["final"]["test_accuracy"], abs=1e-4)


def test_quality_page_is_the_same_as_metrics(client):
    metrics = json.loads((ROOT / "reports" / "metrics.json").read_text(encoding="utf-8"))
    q = client.get("/api/quality").json()
    assert q["scores"]["final"]["macro_f1"] == metrics["final"]["test_macro_f1"]
    assert np.sum(q["confusion"]) == metrics["split"]["test"]


def test_filters_work_together(client):
    r = client.get("/api/wafers", params={"answer": "Donut", "result": "wrong"}).json()
    assert all(w["answer"] == "Donut" and w["label"] != "Donut" for w in r["items"])
    assert r["total"] >= len(r["items"])


def test_bad_questions_get_a_clear_answer(client):
    assert client.get("/api/wafers", params={"answer": "Banana"}).status_code == 400
    assert client.get("/api/wafers/99999999").status_code == 404
    assert client.get("/api/wafers", params={"lot": "' OR 1=1 --"}).json()["total"] == 0
    assert client.post("/api/predict", json={"rows": 30, "cols": 30, "cells": "????"}).status_code == 400
    assert client.post("/api/predict", json=body(np.zeros((30, 30), np.uint8))).status_code == 400
    for address in (f"/api/wafers/{2**63}", "/api/wafers/-1", "/api/wafers?sort=x", "/api/wafers?result=foo", "/api/wafers?check=maybe"):
        r = client.get(address)
        assert r.status_code == 422 and isinstance(r.json()["detail"], str), address
    for text in ('{"rows":NaN,"cols":10,"cells":""}', '{"rows":10,"cols":10,"cells":"","x":Infinity}', '{"rows":10,"cols":10,"cells":"\\ud800"}', "{"):
        r = client.post("/api/predict", content=text, headers={"Content-Type": "application/json"})
        assert 400 <= r.status_code < 500, text


def test_drawn_edge_ring_is_recognised(client):
    m = make_disc(40, 40)
    y, x = np.mgrid[:40, :40]
    r = np.hypot((y + 0.5) / 20 - 1, (x + 0.5) / 20 - 1)
    m[(m > 0) & (r > 0.9)] = 2
    a = client.post("/api/predict", json=body(m)).json()
    assert a["answer"] == "Edge-Ring"
    assert sum(a["probabilities"].values()) == pytest.approx(1, abs=1e-4)


def test_live_answer_is_the_same_as_the_saved_prediction(client):
    with open(ROOT / "reports" / "test_predictions.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[::4001]
    for r in rows:
        w = client.get(f"/api/wafers/{r['wafer_id']}").json()
        assert max(w["probabilities"], key=w["probabilities"].get) == r["pred"]
        assert w["probabilities"][r["pred"]] == pytest.approx(float(r["confidence"]), abs=2e-3)


def test_lots_follow_the_p_chart_formula(client):
    d = client.get("/api/lots").json()
    p = sum(r["defects"] for r in d["lots"]) / sum(r["wafers"] for r in d["lots"])
    assert d["average"] == pytest.approx(p)
    for r in d["lots"]:
        assert r["wafers"] >= 10
        assert r["upper"] == pytest.approx(min(1, p + 3 * (p * (1 - p) / r["wafers"]) ** 0.5))
        assert r["unusual"] == (r["defects"] / r["wafers"] > r["upper"] or r["defects"] == r["wafers"])
    assert any(r["defects"] == r["wafers"] for r in d["lots"])       # these lots must not be hidden


def test_the_average_does_not_depend_on_the_filter(client):
    """A lot must not be above its limit in one list and inside it on its own page."""
    all_sizes = {r["lot"]: r for r in client.get("/api/lots?smallest=2").json()["lots"]}
    for size in (10, 25):
        assert all(all_sizes[r["lot"]] == r for r in client.get(f"/api/lots?smallest={size}").json()["lots"])
    one = client.get("/api/lots/lot3700").json()
    assert one["upper"] == all_sizes["lot3700"]["upper"] and one["average"] == client.get("/api/lots?smallest=25").json()["average"]


def test_every_lot_is_listed_once_or_says_where_it_is(client):
    d = client.get("/api/lots?smallest=2").json()
    every = query("SELECT lot, wafers, repeat_of FROM lots")
    listed = {r["lot"] for r in d["lots"]}
    assert listed == {r["lot"] for r in every if r["wafers"] >= 2 and not r["repeat_of"]}
    assert d["repeats"] == sum(r["repeat_of"] is not None for r in every) > 0
    again = next(r for r in every if r["repeat_of"])
    assert client.get(f"/api/lots/{again['lot']}").json()["repeat_of"] == again["repeat_of"]
    assert again["lot"] in client.get(f"/api/lots/{again['repeat_of']}").json()["repeated_as"]


def test_a_lot_page_shows_all_its_wafers(client):
    for name in ("lot17964", "lot9155"):
        d = client.get(f"/api/lots/{name}").json()
        places = [w["place"] for w in d["items"]]
        assert places == sorted(set(places)) and 1 <= places[0] and places[-1] <= 25
        assert d["wafers"] == len(d["items"]) and d["defects"] == sum(w["answer"] != "none" for w in d["items"])
        assert d["needs_check"] == sum(w["needs_check"] for w in d["items"])
        assert all((w["label"] is None) == (w["is_right"] is None) for w in d["items"])
    assert client.get("/api/lots/lot999999").status_code == 404


def test_random_wafer_does_not_tell_the_answer(client):
    assert set(client.get("/api/random").json()) == {"wafer_id", "rows", "cols", "cells"}


def test_examples_on_the_overview_are_right_answers(client):
    types = client.get("/api/summary").json()["defect_types"]
    assert len(types) == 9
    for t in types:
        w = client.get(f"/api/wafers/{t['wafer_id']}").json()
        assert w["label"] == w["answer"] == t["name"]


def test_a_check_is_saved_changed_and_removed(client):
    first, second = client.get("/api/queue").json()["ids"][:2]
    assert client.get("/api/checks").json()["items"] == []
    r = client.post("/api/checks", json={"wafer_id": first, "decision": "Donut", "note": "=1+1"})
    assert r.status_code == 200 and r.json()["model_version"] == client.get("/api/about").json()["version"]
    client.post("/api/checks", json={"wafer_id": first, "decision": "not sure", "note": "=1+1", "saw_answer": True})
    client.post("/api/checks", json={"wafer_id": second, "decision": "none"})
    items = {c["wafer_id"]: c for c in client.get("/api/checks").json()["items"]}
    assert {k: v["decision"] for k, v in items.items()} == {first: "not sure", second: "none"} and items[first]["saw_answer"] == 1
    assert client.get("/api/queue").json()["done"] == [first, second]
    assert ",'=1+1," in client.get("/api/checks.csv").text       # a note must not become a formula in Excel
    assert client.post("/api/checks", json={"wafer_id": first, "decision": "Banana"}).status_code == 400
    assert client.post("/api/checks", json={"wafer_id": 5, "decision": "none"}).status_code == 404
    for w in (first, second):
        assert client.delete(f"/api/checks/{w}").status_code == 200
    assert client.delete(f"/api/checks/{first}").status_code == 404
    assert set(DECISIONS) == {*CLASSES, "two patterns", "not sure"}


def test_only_blind_checks_are_compared_with_the_model(client):
    """Who has seen the answer of the model often follows it. So such checks do not count as "same as the model"."""
    wafers = client.get("/api/queue?kind=practice").json()["ids"][:4]
    answer = {i: client.get(f"/api/wafers/{i}").json()["answer"] for i in wafers}
    other = {i: next(c for c in CLASSES if c != answer[i]) for i in wafers}

    def check(i, decision, saw=False):
        return client.post("/api/checks", json={"wafer_id": i, "decision": decision, "saw_answer": saw}).json()["saw_answer"]

    assert check(wafers[0], answer[wafers[0]]) == 0
    assert check(wafers[0], answer[wafers[0]]) == 0                     # the same again, for example with a note
    assert check(wafers[1], answer[wafers[1]], saw=True) == 1
    assert (check(wafers[2], other[wafers[2]]), check(wafers[2], answer[wafers[2]])) == (0, 1)        # changed after the answer was shown
    assert check(wafers[3], other[wafers[3]]) == 0
    client.delete(f"/api/checks/{wafers[3]}")
    assert check(wafers[3], answer[wafers[3]]) == 1                     # deleted and decided again
    d = client.get("/api/checks").json()
    assert (len(d["items"]), d["blind"], d["named"], d["same_as_model"]) == (4, 1, 1, 1)
    client.post(f"/api/seen/{wafers[0]}")                               # its window was opened after the check: the check stays blind
    assert check(wafers[0], answer[wafers[0]]) == 0
    opened = client.get("/api/queue?kind=practice").json()["ids"][4]
    client.post(f"/api/seen/{opened}")                                  # its window was opened before the check
    assert check(opened, "none") == 1
    for i in [*wafers, opened]:
        client.delete(f"/api/checks/{i}")


def test_the_same_wafers_can_be_checked_again(client):
    used = {i for i in client.get("/api/queue?kind=practice").json()["ids"][:5]}        # seen in the test above
    wafers = [i for i in client.get("/api/queue?kind=practice").json()["ids"] if i not in used][:AGAIN]
    for n, i in enumerate(wafers):
        assert client.get("/api/queue?kind=again").json()["ids"] == []                  # not before there are enough
        client.post("/api/checks", json={"wafer_id": i, "decision": "Loc" if n % 2 else "none"})
    again = client.get("/api/queue?kind=again").json()
    assert sorted(again["ids"]) == sorted(wafers) and again["ids"] != wafers and again["done"] == []
    for i in again["ids"][:5]:
        assert client.post("/api/checks", json={"wafer_id": i, "decision": "Loc", "second": True}).status_code == 200
    d = client.get("/api/checks").json()
    assert (d["twice"], d["same_twice"]) == (5, sum(wafers.index(i) % 2 for i in again["ids"][:5]))
    assert {r["decision"] for r in d["items"]} == {"Loc", "none"} and len(d["items"]) == AGAIN           # the first decision stays
    assert client.get("/api/queue?kind=again").json()["done"] == again["ids"][:5]
    assert client.post("/api/checks", json={"wafer_id": next(iter(used)), "decision": "Loc", "second": True}).status_code == 400
    # A first decision that is changed later must not make the result better. The list stays as it was.
    odd = next(i for i in again["ids"][:5] if wafers.index(i) % 2 == 0)
    client.post("/api/checks", json={"wafer_id": odd, "decision": "Loc"})
    after = client.get("/api/checks").json()
    assert (after["twice"], after["same_twice"]) == (4, d["same_twice"])
    assert client.get("/api/queue?kind=again").json() == {**again, "done": again["ids"][:5]}
    for i in wafers:
        client.delete(f"/api/checks/{i}")
    assert client.get("/api/checks").json()["twice"] == 0


def test_the_lists_for_a_person_hold_the_right_wafers(client):
    saved = {r["wafer_id"]: r for r in query("SELECT w.wafer_id, w.label_id, p.needs_check FROM wafers w JOIN predictions p USING (wafer_id) JOIN model_runs USING (run_id) WHERE is_final = 1")}
    total = client.get("/api/summary").json()["total"]
    sure = client.get("/api/queue?kind=sure").json()["ids"]
    assert len(set(sure)) == 50 and all(saved[i]["label_id"] is not None and not saved[i]["needs_check"] for i in sure)
    rest = client.get("/api/queue?kind=no-label").json()["ids"]
    assert len(rest) == total["no_label_check"] > 1000 and all(saved[i]["label_id"] is None and saved[i]["needs_check"] for i in rest)


def test_the_work_list_starts_with_the_least_sure_wafers(client):
    ids = client.get("/api/queue").json()["ids"]
    assert len(ids) == client.get("/api/summary").json()["total"]["needs_check"]
    sure = [client.get(f"/api/wafers/{i}").json()["confidence"] for i in ids[:3] + ids[-1:]]
    assert sure == sorted(sure)
    practice = client.get("/api/queue?kind=practice").json()["ids"]
    labels = {r["wafer_id"]: r["label"] for r in query("SELECT wafer_id, label FROM test_answers")}
    order = [labels[i] for i in practice]
    assert Counter(order) == dict.fromkeys(CLASSES, 10)
    assert all(len(set(order[k:k + 4])) > 1 for k in range(87))       # never the same pattern four times in a row


def test_search_finds_wafers_and_lots(client):
    r = client.get("/api/find", params={"text": " LOT 45634 "}).json()
    assert r["lot"]["lot"] == "lot45634" and r["wafer"] is None
    wafer = client.get("/api/wafers").json()["items"][0]["wafer_id"]
    assert client.get("/api/find", params={"text": str(wafer)}).json()["wafer"]["wafer_id"] == wafer
    assert client.get("/api/find", params={"text": "'; DROP TABLE lots"}).json() == {"wafer": None, "lot": None}


def test_the_csv_file_has_the_same_wafers_as_the_page(client):
    ask = {"label": "any-defect", "answer": "none", "check": "no"}
    text = client.get("/api/wafers.csv", params=ask).text
    rows = list(csv.DictReader(text.lstrip("\ufeff").splitlines()))
    assert text.startswith("\ufeff") and len(rows) == client.get("/api/wafers", params=ask).json()["total"]
    assert all(r["answer"] == "none" != r["label"] and r["needs_check"] == "0" for r in rows)


def test_a_lot_name_with_a_space_is_found(client):
    assert client.get("/api/wafers?lot=Lot 45634").json()["total"] == client.get("/api/wafers?lot=lot45634").json()["total"] > 0
