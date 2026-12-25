"""Local dashboard server. Start it with "Open dashboard.cmd". It only answers on this computer (127.0.0.1),
or in the home Wi-Fi if it was started with "Open on iPhone.cmd".

phone/source.js gives the same answers inside the iPhone app. A test compares both, so change them together.
"""
import base64
import csv
import io
import json
import os
import random
import re
import sqlite3
import time
import zlib
from contextlib import asynccontextmanager, closing
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import numpy as np
import segno
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi import Path as InAddress
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import checks
from wafer.common import CLASSES, FAIL, MODELS, REPORTS, ROOT, file_hash
from wafer.inference import WaferModel
from wafer.patterns import EXAMPLES

HERE = Path(__file__).resolve().parent
DB = Path(os.environ.get("WAFER_DB") or ROOT / "wafer.db")
WIFI = os.environ.get("WAFER_ADDRESS")      # set by "Open on iPhone.cmd": the address of this computer in the home Wi-Fi
PAGE = 48
PRACTICE = 10     # wafers of each pattern in the practice list
SAMPLE = 50       # wafers in the random check of sure answers
ENOUGH = 10       # smaller lots say little, so they do not count in the average of the lots
AGAIN = 20        # wafers that a person checks a second time
DECISIONS = [*CLASSES, "two patterns", "not sure"]
ORDER = {
    "unsure": "p.confidence ASC, w.wafer_id",
    "sure": "p.confidence DESC, w.wafer_id",
    "fails": "w.fail_rate DESC, w.wafer_id",
    "id": "w.wafer_id",
}


@asynccontextmanager
async def start(app: FastAPI):
    if not DB.is_file():
        raise RuntimeError("wafer.db is missing. Build it first, see README.md (python scripts/10_database.py).")
    run = query("SELECT * FROM model_runs WHERE is_final = 1")[0]
    if file_hash(MODELS / "best.onnx") != run["file_sha256"]:
        raise RuntimeError("wafer.db was made with another model file. Build it again: python scripts/10_database.py")
    app.state.run = run
    app.state.model = WaferModel()
    app.state.quality = json.loads((REPORTS / "dashboard_quality.json").read_text(encoding="utf-8"))
    app.state.ideas = json.loads((HERE / "ideas.json").read_text(encoding="utf-8"))
    yield


app = FastAPI(title="Wafer defect detector", lifespan=start, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000)
# Only these names in the address are answered. So a strange website cannot reach the dashboard under its own name.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", *([urlsplit(WIFI).hostname] if WIFI else [])])


@app.middleware("http")
async def safe_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return response


def query(sql: str, args=()) -> list[dict]:
    with closing(sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args)]


def pack_map(blob: bytes) -> str:
    """The database keeps maps compressed. The browser gets base64, one byte for one die."""
    return base64.b64encode(zlib.decompress(blob)).decode()


FINAL = "p.run_id = (SELECT run_id FROM model_runs WHERE is_final = 1)"
# All wafers of the test lots. t is the label: it is empty for wafers that are not in the test.
ALL = f"""FROM wafers w
JOIN predictions p ON p.wafer_id = w.wafer_id AND {FINAL}
JOIN defect_types a ON a.defect_id = p.answer_id
LEFT JOIN defect_types t ON t.defect_id = w.label_id"""
# Only the wafers of the test. All numbers about "right" and "wrong" come from here.
TEST = ALL.replace("LEFT JOIN", "JOIN")
FIELDS = """w.wafer_id, w.lot, w.place, w.map_rows AS rows, w.map_cols AS cols, w.dies, w.failed_dies, w.fail_rate,
t.name AS label, a.name AS answer, p.confidence, p.is_right, p.needs_check"""


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/about")
def about():
    run = app.state.run
    return {"model": run["name"], "version": run["version"], "date": run["run_date"], "fingerprint": run["file_sha256"][:12],
            "limits": app.state.model.check_limits, "phone_app": False, "address": WIFI,
            "code": ["".join(map(str, row)) for row in segno.make(f"{WIFI}/", error="m").matrix] if WIFI else None}


@app.get("/api/summary")
@lru_cache     # the database does not change while the server runs
def summary():
    total = query(f"""SELECT COUNT(*) AS wafers, COUNT(DISTINCT w.lot) AS lots, SUM(a.name <> 'none') AS with_defect,
                      SUM(p.needs_check) AS needs_check, SUM(p.is_right) AS right,
                      SUM(p.needs_check = 0) AS automatic, SUM(p.needs_check = 0 AND p.is_right = 1) AS automatic_right,
                      SUM(t.name <> 'none') AS label_defect, SUM(t.name <> 'none' AND a.name <> 'none') AS found,
                      SUM(t.name <> 'none' AND a.name = 'none' AND p.needs_check = 0) AS missed_unseen,
                      SUM(t.name = 'none' AND a.name <> 'none') AS false_alarms,
                      SUM(t.name <> 'none' AND p.is_right = 1) AS right_name,
                      1.0 - 1.0 * SUM(w.failed_dies) / SUM(w.dies) AS die_yield {TEST}""")[0]
    total |= query(f"SELECT COUNT(*) AS no_label, SUM(p.needs_check) AS no_label_check {ALL} WHERE w.label_id IS NULL")[0]
    types = query(f"""SELECT a.name, COUNT(*) AS wafers, SUM(p.needs_check) AS needs_check, AVG(w.fail_rate) AS fail_rate,
                      SUM(w.failed_dies) AS failed_dies {TEST} GROUP BY a.name ORDER BY wafers DESC""")
    info = query(f"""SELECT t.defect_id, t.name, t.looks_like, t.often_linked_to, t.first_look, w.wafer_id,
                     w.map_rows AS rows, w.map_cols AS cols, m.cells {TEST} JOIN wafer_maps m ON m.wafer_id = w.wafer_id
                     WHERE w.wafer_id IN ({",".join("?" * len(EXAMPLES))}) ORDER BY t.defect_id""", list(EXAMPLES.values()))
    for r in info:
        r["cells"] = pack_map(r["cells"])
    return {"total": total, "types": types, "defect_types": info}


class Filters:
    """The filters of the Wafers page. They become one WHERE part with ? for every value."""

    def __init__(self, answer: str = "", label: str = "", lot: str = "",
                 result: Literal["", "right", "wrong"] = "", check: Literal["", "yes", "no"] = "",
                 low: float = Query(0, ge=0, le=1), high: float = Query(1, ge=0, le=1),
                 sort: Literal["unsure", "sure", "fails", "id"] = "unsure"):
        where, self.args, self.order = ["p.confidence >= ?", "p.confidence <= ?"], [low, high], ORDER[sort]
        for column, value in (("a.name", answer), ("t.name", label)):
            if value == "any-defect":
                where.append(f"{column} <> 'none'")
            elif value:
                if value not in CLASSES:
                    raise HTTPException(400, f"Unknown defect type: {value}")
                where.append(f"{column} = ?")
                self.args.append(value)
        if lot.strip():
            where.append("w.lot = ?")
            self.args.append(lot_name(lot))
        if result:
            where.append(f"p.is_right = {int(result == 'right')}")
        if check:
            where.append(f"p.needs_check = {int(check == 'yes')}")
        self.where = " AND ".join(where)


def lot_name(text: str) -> str:
    """ "45634", "Lot 45634" and "lot45634" are the same lot."""
    name = re.sub(r"\s", "", text).lower()
    return name if name.startswith("lot") else f"lot{name}"


@app.get("/api/wafers")
def wafers(f: Filters = Depends(), page: int = Query(1, ge=1, le=10_000)):
    total = query(f"SELECT COUNT(*) AS n {TEST} WHERE {f.where}", f.args)[0]["n"]
    items = query(f"""SELECT {FIELDS}, m.cells {TEST} JOIN wafer_maps m ON m.wafer_id = w.wafer_id
                      WHERE {f.where} ORDER BY {f.order} LIMIT ? OFFSET ?""", [*f.args, PAGE, (page - 1) * PAGE])
    for r in items:
        r["cells"] = pack_map(r["cells"])
    return {"total": total, "page": page, "pages": max(1, -(-total // PAGE)), "items": items}


def as_file(rows: list[dict], columns: list[str], name: str) -> Response:
    """A CSV file that Excel opens with a double-click: UTF-8 with a mark at the start.
    A text that starts like a formula (=, +, -, @) gets a ' in front, so that Excel shows it and does not run it."""
    def cell(v):
        return f"'{v}" if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v

    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(columns)
    w.writerows([cell(r[c]) for c in columns] for r in rows)
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


WAFER_COLUMNS = ["wafer_id", "lot", "place", "answer", "confidence", "needs_check", "label", "is_right", "dies", "failed_dies"]


@app.get("/api/wafers.csv")
def wafers_file(f: Filters = Depends()):
    return as_file(query(f"SELECT {FIELDS} {TEST} WHERE {f.where} ORDER BY {f.order}", f.args), WAFER_COLUMNS, "wafers.csv")


@app.get("/api/wafers/{wafer_id}")
def one_wafer(wafer_id: int = InAddress(ge=0, le=10**9)):
    found = query(f"SELECT {FIELDS}, a.first_look, m.cells {ALL} JOIN wafer_maps m ON m.wafer_id = w.wafer_id WHERE w.wafer_id = ?", [wafer_id])
    if not found:
        raise HTTPException(404, "This wafer is not in the lots of the test.")
    r = found[0]
    cells = np.frombuffer(zlib.decompress(r["cells"]), np.uint8).reshape(r["rows"], r["cols"])
    r["cells"] = pack_map(r["cells"])
    out = app.state.model.explain(cells)
    r |= {"probabilities": out["probabilities"], "heat": out["heat"]}
    r["same_lot"] = query("SELECT COUNT(*) AS n FROM wafers WHERE lot = ? AND split IN ('test', 'extra')", [r["lot"]])[0]["n"]
    r["my_check"] = next((c | {"second_decision": checks.second_round().get(wafer_id)} for c in checks.read() if c["wafer_id"] == wafer_id), None)
    return r


@app.get("/api/find")
def find(text: str = Query(max_length=40)):
    """The wafer and the lot with this number, if they exist."""
    number = re.fullmatch(r"(lot|wafer)?0*(\d{1,9})", re.sub(r"\s", "", text).lower())
    if not number:
        return {"wafer": None, "lot": None}
    kind, n = number.groups()
    wafer = [] if kind == "lot" else query(f"SELECT w.wafer_id, w.lot, a.name AS answer {ALL} WHERE w.wafer_id = ?", [int(n)])
    lot = [] if kind == "wafer" else query("SELECT lot, wafers, defects FROM lots WHERE lot = ?", [f"lot{int(n)}"])
    return {"wafer": wafer[0] if wafer else None, "lot": lot[0] if lot else None}


@app.get("/api/random")
def random_wafer():
    """A test wafer without its answer. Every type has the same chance, so rare patterns also come."""
    r = query(f"""SELECT w.wafer_id, w.map_rows AS rows, w.map_cols AS cols, m.cells {TEST}
                  JOIN wafer_maps m ON m.wafer_id = w.wafer_id WHERE t.name = ? ORDER BY RANDOM() LIMIT 1""", [random.choice(CLASSES)])[0]
    r["cells"] = pack_map(r["cells"])
    return r


class Drawing(BaseModel):
    rows: int = Field(ge=10, le=220)
    cols: int = Field(ge=10, le=220)
    cells: str = Field(max_length=70_000)


@app.post("/api/predict")
def predict(d: Drawing):
    try:
        flat = np.frombuffer(base64.b64decode(d.cells, validate=True), np.uint8)
    except ValueError as e:
        raise HTTPException(400, "The map could not be read.") from e
    if flat.size != d.rows * d.cols or flat.max(initial=0) > FAIL:
        raise HTTPException(400, "The map has the wrong size or unknown values.")
    if not flat.any():
        raise HTTPException(400, "The map has no dies.")
    return app.state.model.explain(flat.reshape(d.rows, d.cols))


@app.get("/api/lots")
def lots(smallest: int = Query(ENOUGH, ge=2, le=25)):
    return lot_table(smallest)


@lru_cache
def lot_table(smallest: int = ENOUGH) -> dict:
    """Share of wafers with a defect pattern per lot, with p-chart limits: p + 3 * sqrt(p (1 - p) / n).
    All wafers of the lot count, also the ones without a label. A lot where every wafer has a defect is always unusual.
    Lots with the same wafers as another lot do not count again."""
    every = query("""SELECT l.lot, l.wafers, l.defects, l.needs_check, a.name AS top_type, l.same_places, l.same_places_by_luck, l.change_after,
                     l.fail_rate
                     FROM lots l JOIN defect_types a ON a.defect_id = l.top_type_id WHERE l.repeat_of IS NULL""")
    base = [r for r in every if r["wafers"] >= ENOUGH]          # the average never depends on the size that the page shows
    p = sum(r["defects"] for r in base) / sum(r["wafers"] for r in base)
    for r in every:
        r["rate"] = r["defects"] / r["wafers"]
        r["upper"] = upper_limit(p, r["wafers"])
        r["unusual"] = r["rate"] > r["upper"] or r["defects"] == r["wafers"]
    # How many places fail on most wafers of a normal lot? 19 of 20 normal lots have this number or less.
    normal = sorted(r["same_places"] for r in base if not r["unusual"])
    usual = normal[int(0.95 * (len(normal) - 1))]
    for r in every:
        r["shared"] = r["same_places"] > usual and r["same_places"] > 3 * r["same_places_by_luck"]
    rows = sorted((r for r in every if r["wafers"] >= smallest), key=lambda r: int(r["lot"][3:]))
    return {"average": p, "wafers": sum(r["wafers"] for r in rows), "usual_places": usual, "lots": rows, "small_lots": len(every) - len(rows),
            "repeats": query("SELECT COUNT(*) AS n FROM lots WHERE repeat_of IS NOT NULL")[0]["n"]}


def upper_limit(p: float, wafers: int) -> float:
    return min(1.0, p + 3 * (p * (1 - p) / wafers) ** 0.5)


@app.get("/api/lots/{lot}")
def one_lot(lot: str = InAddress(max_length=20)):
    """One lot, and all its wafers with their maps in the order of their place in the lot."""
    found = query("SELECT l.*, a.name AS top_type, a.first_look FROM lots l JOIN defect_types a ON a.defect_id = l.top_type_id WHERE l.lot = ?", [lot_name(lot)])
    if not found:
        raise HTTPException(404, "This lot is not in the test.")
    items = query(f"SELECT {FIELDS}, m.cells {ALL} JOIN wafer_maps m ON m.wafer_id = w.wafer_id WHERE w.lot = ? ORDER BY w.place", [found[0]["lot"]])
    for r in items:
        r["cells"] = pack_map(r["cells"])
    table = lot_table()
    del found[0]["top_type_id"]
    found[0]["repeated_as"] = [r["lot"] for r in query("SELECT lot FROM lots WHERE repeat_of = ? ORDER BY CAST(SUBSTR(lot, 4) AS INTEGER)", [found[0]["lot"]])]
    return found[0] | {"average": table["average"], "upper": upper_limit(table["average"], len(items)), "usual_places": table["usual_places"], "items": items}


# ---- Checks by a person ----
class Decision(BaseModel):
    wafer_id: int = Field(ge=0, le=10**9)
    decision: str = Field(max_length=20)
    note: str = Field("", max_length=500)
    saw_answer: bool = False
    second: bool = False      # the same wafer again, see the list "again"


@app.get("/api/checks")
def all_checks():
    """What the person decided so far, next to the label of the dataset. Only decisions made before the person saw the answer are
    compared with the model and the label."""
    rows, second = checks.read(), checks.second_round()
    label = {r["wafer_id"]: r for r in query(f"SELECT w.wafer_id, w.lot, w.place, t.name AS label {ALL} WHERE w.wafer_id IN ({','.join('?' * len(rows))})",
                                             [r["wafer_id"] for r in rows])} if rows else {}
    items = [r | {k: label.get(r["wafer_id"], {}).get(k) for k in ("lot", "place", "label")} | {"second_decision": second.get(r["wafer_id"])} for r in rows]
    blind = [r for r in items if not r["saw_answer"]]
    named = [r for r in blind if r["decision"] in CLASSES]
    labelled, twice = [r for r in named if r["label"]], [r for r in blind if r["second_decision"]]
    return {"items": items, "blind": len(blind), "named": len(named), "same_as_model": sum(r["decision"] == r["model_answer"] for r in named),
            "with_label": len(labelled), "same_as_label": sum(r["decision"] == r["label"] for r in labelled),
            "twice": len(twice), "same_twice": sum(r["decision"] == r["second_decision"] for r in twice)}


@app.post("/api/checks")
def save_check(d: Decision):
    if d.decision not in DECISIONS:
        raise HTTPException(400, "Unknown decision.")
    found = query(f"SELECT a.name AS answer, p.confidence {ALL} WHERE w.wafer_id = ?", [d.wafer_id])
    if not found:
        raise HTTPException(404, "This wafer is not in the lots of the test.")
    if d.second:
        first = next((r for r in checks.read() if r["wafer_id"] == d.wafer_id), None)
        if not first:
            raise HTTPException(400, "This wafer has no first check.")
        checks.save_second(d.wafer_id, d.decision)
        return first | {"second_decision": d.decision}
    return checks.save(d.wafer_id, d.decision, d.note.strip(), d.saw_answer, found[0]["answer"], found[0]["confidence"], app.state.run["version"])


@app.post("/api/seen/{wafer_id}")
def seen(wafer_id: int = InAddress(ge=0, le=10**9)):
    checks.mark_seen(wafer_id)
    return {"seen": wafer_id}


@app.delete("/api/checks/{wafer_id}")
def remove_check(wafer_id: int = InAddress(ge=0, le=10**9)):
    if not checks.remove(wafer_id):
        raise HTTPException(404, "There is no saved check for this wafer.")
    return {"removed": wafer_id}


CHECK_COLUMNS = ["wafer_id", "lot", "place", "decision", "label", "model_answer", "model_confidence", "saw_answer", "second_decision", "note", "model_version", "checked_at"]


@app.get("/api/checks.csv")
def checks_file():
    return as_file(all_checks()["items"], CHECK_COLUMNS, "my_checks.csv")


@app.get("/api/queue")
def queue(kind: Literal["unsure", "no-label", "sure", "practice", "again", "lot"] = "unsure", lot: str = Query("", max_length=20)):
    """The numbers of the wafers to check, in order. The answer and the label stay hidden."""
    if kind == "again":         # the first wafers that the person checked without seeing the answer, in an order that no other list has
        second = checks.second_round()          # when the second round has started, its wafers stay in the list
        first = [r["wafer_id"] for r in reversed(checks.read()) if not r["saw_answer"] or r["wafer_id"] in second][:AGAIN]
        ids = sorted(first, key=lambda i: (i * 69621 % 99989, i)) if len(first) == AGAIN or second else []
        return {"ids": ids, "done": [i for i in ids if i in second]}
    if kind == "sure":          # nobody would check these. A random sample shows how often the model is wrong there
        rows = query(f"SELECT w.wafer_id {TEST} WHERE p.needs_check = 0 ORDER BY {CHOOSE} LIMIT {SAMPLE}")
    elif kind == "no-label":
        rows = query(f"SELECT w.wafer_id {ALL} WHERE w.label_id IS NULL AND p.needs_check = 1 ORDER BY {ORDER['unsure']}")
    elif kind == "practice":    # the same wafers for everybody: some of each pattern, in a mixed order
        rows = query(f"""SELECT wafer_id FROM (SELECT w.wafer_id, ROW_NUMBER() OVER (PARTITION BY t.name ORDER BY {CHOOSE}) AS place {TEST})
                         WHERE place <= {PRACTICE} ORDER BY {MIX}""")
    elif kind == "lot":
        rows = query(f"SELECT w.wafer_id {ALL} WHERE w.lot = ? AND p.needs_check = 1 ORDER BY w.place", [lot_name(lot)])
    else:
        rows = query(f"SELECT w.wafer_id {TEST} WHERE p.needs_check = 1 ORDER BY {ORDER['unsure']}")
    done = {r["wafer_id"] for r in checks.read()}
    ids = [r["wafer_id"] for r in rows]
    return {"ids": ids, "done": [i for i in ids if i in done]}


# Two fixed mixes for these lists, the same on every computer and in the iPhone app. The first one chooses the wafers, the
# second one makes the order. With only one mix, all wafers without a pattern would come first.
CHOOSE = "(w.wafer_id * 7919) % 100003, w.wafer_id"
MIX = "(wafer_id * 48271) % 99991, wafer_id"


@app.get("/api/selftest")
def selftest(wafers: int = Query(20, ge=1, le=200)):
    """Does the model give the saved answers on this computer?"""
    rows = query(f"""SELECT a.name AS answer, p.confidence, w.map_rows AS rows, w.map_cols AS cols, m.cells {TEST}
                     JOIN wafer_maps m ON m.wafer_id = w.wafer_id ORDER BY RANDOM() LIMIT ?""", [wafers])
    start, same = time.perf_counter(), 0
    for r in rows:
        out = app.state.model.explain(np.frombuffer(zlib.decompress(r["cells"]), np.uint8).reshape(r["rows"], r["cols"]))
        same += out["answer"] == r["answer"] and abs(out["confidence"] - r["confidence"]) < 0.01
    return {"wafers": len(rows), "same": same, "milliseconds": (time.perf_counter() - start) / len(rows) * 1000}


@app.get("/api/quality")
def quality():
    return app.state.quality


@app.get("/api/ideas")
def ideas():
    return app.state.ideas


@app.exception_handler(RequestValidationError)
def bad_question(request, error):
    return JSONResponse({"detail": "This question has a missing or wrong value."}, 422)


@app.exception_handler(sqlite3.Error)
def database_problem(request, error):
    return JSONResponse({"detail": "The database could not be read. Close other programs that use it and try again."}, 500)


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
