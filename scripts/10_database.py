"""Build wafer.db (SQLite) from the split, the saved predictions, the other wafers of the test lots and the experiment table."""
import csv
import json
import sqlite3
import sys
import zlib
from collections import defaultdict
from itertools import chain
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wafer.common import CLASSES, MODELS, PROCESSED, REPORTS, ROOT, WaferMaps, file_hash  # noqa: E402
from wafer.inference import unsure  # noqa: E402
from wafer.lots import describe  # noqa: E402
from wafer.patterns import PATTERNS  # noqa: E402

TABLES = """
CREATE TABLE defect_types (
    defect_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
    looks_like TEXT NOT NULL, often_linked_to TEXT NOT NULL, first_look TEXT NOT NULL);
-- place: the number of the wafer in its lot, 1 to 25.
-- split 'extra': a wafer of a test lot that is not in the test (no label, or removed when the data was cleaned). It has no label here.
CREATE TABLE wafers (
    wafer_id INTEGER PRIMARY KEY, lot TEXT NOT NULL, place INTEGER NOT NULL CHECK (place BETWEEN 1 AND 25), group_id TEXT,
    split TEXT NOT NULL CHECK (split IN ('train', 'val', 'test', 'extra')),
    label_id INTEGER REFERENCES defect_types (defect_id),
    map_rows INTEGER NOT NULL, map_cols INTEGER NOT NULL,
    dies INTEGER NOT NULL, failed_dies INTEGER NOT NULL, fail_rate REAL NOT NULL,
    CHECK ((split = 'extra') = (label_id IS NULL)));
-- Maps of all wafers of the test lots. One byte for each die (0 outside, 1 good, 2 failed), row by row, zlib compressed.
CREATE TABLE wafer_maps (wafer_id INTEGER PRIMARY KEY REFERENCES wafers (wafer_id), cells BLOB NOT NULL);
-- version and file_sha256 say exactly which model file made the predictions.
CREATE TABLE model_runs (
    run_id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('baseline', 'experiment', 'final')), run_date TEXT, parameters TEXT,
    val_macro_f1 REAL, val_accuracy REAL, test_macro_f1 REAL, test_accuracy REAL, is_final INTEGER NOT NULL DEFAULT 0,
    version TEXT, file_sha256 TEXT);
-- is_right is empty if the wafer has no label.
CREATE TABLE predictions (
    run_id INTEGER NOT NULL REFERENCES model_runs (run_id), wafer_id INTEGER NOT NULL REFERENCES wafers (wafer_id),
    answer_id INTEGER NOT NULL REFERENCES defect_types (defect_id), confidence REAL NOT NULL,
    is_right INTEGER, needs_check INTEGER, PRIMARY KEY (run_id, wafer_id)) WITHOUT ROWID;
-- One line for each lot of the test, made from the answers of the final model for all its wafers. wafer/lots.py explains the numbers.
-- repeat_of: this lot holds the same wafers as that lot (maybe they were tested again), so it does not count in the list of lots.
-- fail_rate: share of the dies that failed. same_places: so many die places fail on at least "most" of the stacked wafers.
-- change_after: the defects start or stop after this place. part_...: the same places again, only for the side with more defects.
CREATE TABLE lots (
    lot TEXT PRIMARY KEY, wafers INTEGER NOT NULL, defects INTEGER NOT NULL, needs_check INTEGER NOT NULL,
    top_type_id INTEGER NOT NULL REFERENCES defect_types (defect_id), fail_rate REAL NOT NULL,
    stacked INTEGER NOT NULL, most INTEGER NOT NULL, places INTEGER NOT NULL, same_places INTEGER NOT NULL, same_places_by_luck REAL NOT NULL,
    change_after INTEGER, before_defects INTEGER, before_wafers INTEGER, after_defects INTEGER, after_wafers INTEGER,
    part_stacked INTEGER, part_most INTEGER, part_same_places INTEGER, part_same_places_by_luck REAL,
    odd_defects INTEGER, odd_wafers INTEGER, even_defects INTEGER, even_wafers INTEGER,
    repeat_of TEXT REFERENCES lots (lot));
"""
VIEW = """
-- The answers of the final model for the wafers of the test, with the names of the patterns. Most SQL questions start here.
CREATE VIEW test_answers AS
SELECT w.wafer_id, w.lot, w.place, t.name AS label, a.name AS answer, p.confidence, p.is_right, p.needs_check, w.dies, w.failed_dies
FROM predictions p
JOIN model_runs r ON r.run_id = p.run_id AND r.is_final = 1
JOIN wafers w ON w.wafer_id = p.wafer_id AND w.split = 'test'
JOIN defect_types t ON t.defect_id = w.label_id
JOIN defect_types a ON a.defect_id = p.answer_id;
"""
INDEXES = """
CREATE UNIQUE INDEX wafers_by_lot ON wafers (lot, place);
CREATE INDEX wafers_by_label ON wafers (split, label_id);
CREATE INDEX predictions_by_wafer ON predictions (wafer_id);
CREATE INDEX predictions_by_answer ON predictions (run_id, answer_id, confidence);
CREATE INDEX predictions_to_check ON predictions (run_id, needs_check);
"""


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_maps(name: str) -> tuple[WaferMaps, dict]:
    with np.load(PROCESSED / name) as z:
        return WaferMaps(z["cells"], z["shapes"]), {k: z[k] for k in z.files if k not in ("cells", "shapes")}


def die_counts(maps: WaferMaps) -> tuple[list, list]:
    return tuple(np.add.reduceat(on.astype(np.int64), maps.starts[:-1]).tolist() for on in (maps.cells > 0, maps.cells == 2))


def lot_lines(con: sqlite3.Connection, run: int):
    """The lines of the table "lots"."""
    lots = defaultdict(list)
    for lot, *wafer in con.execute("""SELECT w.lot, w.place, a.name, p.needs_check, w.map_rows, w.map_cols, m.cells, a.defect_id
                                      FROM wafers w JOIN wafer_maps m ON m.wafer_id = w.wafer_id
                                      JOIN predictions p ON p.wafer_id = w.wafer_id AND p.run_id = ?
                                      JOIN defect_types a ON a.defect_id = p.answer_id ORDER BY w.lot, w.place""", [run]):
        lots[lot].append(wafer)
    columns = ("fail_rate", "stacked", "most", "places", "same_places", "same_places_by_luck", "change_after", "before_defects", "before_wafers",
               "after_defects", "after_wafers", "part_stacked", "part_most", "part_same_places", "part_same_places_by_luck", "odd_defects", "odd_wafers", "even_defects", "even_wafers")
    repeats = json.loads((PROCESSED / "lot_repeats.json").read_text(encoding="utf-8"))
    for lot, wafers in lots.items():
        d = describe([w[0] for w in wafers], [w[1] for w in wafers],
                     [np.frombuffer(zlib.decompress(w[5]), np.uint8).reshape(w[3], w[4]) for w in wafers])
        yield (lot, d["wafers"], d["defects"], sum(w[2] for w in wafers), CLASSES.index(d["top_type"]), *(d.get(c) for c in columns), repeats.get(lot))


def main() -> None:
    split = read_csv(PROCESSED / "split.csv")
    metrics = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    final = json.loads((MODELS / "final.json").read_text(encoding="utf-8"))
    number = {c: i for i, c in enumerate(CLASSES)}
    maps, _ = read_maps("maps.npz")
    others, other = read_maps("lot_wafers.npz")
    with np.load(PROCESSED / "labelled.npz") as z:
        place = dict(zip(z["wafer_id"].tolist(), z["place"].tolist()))

    new = ROOT / "wafer.db.new"
    new.unlink(missing_ok=True)
    con = sqlite3.connect(new)
    con.executescript(TABLES)
    con.executemany("INSERT INTO defect_types VALUES (?, ?, ?, ?, ?)", [(number[c], c, *PATTERNS[c]) for c in CLASSES])

    dies, failed = die_counts(maps)
    known = ((int(r["wafer_id"]), r["lot"], place[int(r["wafer_id"])], r["group_id"], r["split"], number[r["label"]],
              *maps.shapes[i].tolist(), dies[i], failed[i], failed[i] / dies[i]) for i, r in enumerate(split))
    dies2, failed2 = die_counts(others)
    extra = ((int(w), str(other["lot"][i]), int(other["place"][i]), None, "extra", None,
              *others.shapes[i].tolist(), dies2[i], failed2[i], failed2[i] / dies2[i]) for i, w in enumerate(other["wafer_id"]))
    con.executemany(f"INSERT INTO wafers VALUES ({', '.join('?' * 11)})", chain(known, extra))
    con.executemany("INSERT INTO wafer_maps VALUES (?, ?)", chain(
        ((int(r["wafer_id"]), zlib.compress(maps[i].tobytes(), 9)) for i, r in enumerate(split) if r["split"] == "test"),
        ((int(w), zlib.compress(others[i].tobytes(), 9)) for i, w in enumerate(other["wafer_id"]))))

    runs = [("BASE", metrics["baseline"]["name"], "baseline", None, None, final["baseline_val_macro_f1"],
             final["baseline_val_accuracy"], metrics["baseline"]["test_macro_f1"], metrics["baseline"]["test_accuracy"], 0, None,
             file_hash(MODELS / "baseline_lightgbm.txt")),
            ("FINAL", metrics["final"]["name"], "final", final["date"], json.dumps(final["recipe"]), final["val_macro_f1"],
             final["val_accuracy"], metrics["final"]["test_macro_f1"], metrics["final"]["test_accuracy"], 1, final["version"],
             file_hash(MODELS / "best.onnx"))]
    runs += [(r["id"], r["change"], "experiment", r["date"], r["params"], float(r["val_macro_f1"]),
              float(r["val_accuracy"]), None, None, 0, None, None) for r in read_csv(REPORTS / "experiments.csv")]
    con.executemany("INSERT INTO model_runs (code, name, kind, run_date, parameters, val_macro_f1, val_accuracy, test_macro_f1, "
                    f"test_accuracy, is_final, version, file_sha256) VALUES ({', '.join('?' * 12)})", runs)

    run_id = dict(con.execute("SELECT code, run_id FROM model_runs"))
    limits = final["check_limits"]
    add = "INSERT INTO predictions VALUES (?, ?, ?, ?, ?, ?)"
    for code, name in (("FINAL", "test_predictions.csv"), ("BASE", "test_predictions_baseline.csv")):
        con.executemany(add, ((run_id[code], int(r["wafer_id"]), number[r["pred"]], float(r["confidence"]), int(r["pred"] == r["true"]),
                               int(unsure(number[r["pred"]], float(r["confidence"]), limits)) if code == "FINAL" else None)
                              for r in read_csv(REPORTS / name)))
    con.executemany(add, ((run_id["FINAL"], int(w), int(a), round(float(c), 6), None, int(unsure(a, round(float(c), 6), limits)))
                          for w, a, c in zip(other["wafer_id"], other["answer"], other["confidence"])))
    con.executemany(f"INSERT INTO lots VALUES ({', '.join('?' * 25)})", lot_lines(con, run_id["FINAL"]))
    con.executescript(INDEXES + VIEW)
    con.commit()
    con.execute("ANALYZE")
    con.commit()
    problems = con.execute("PRAGMA foreign_key_check").fetchall()
    for table in ("defect_types", "wafers", "wafer_maps", "model_runs", "predictions", "lots"):
        print(table, con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    con.close()
    if problems:
        sys.exit(f"broken links in the database: {problems[:3]}")
    new.replace(ROOT / "wafer.db")


if __name__ == "__main__":
    main()
