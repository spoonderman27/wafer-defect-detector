"""Decisions of a person. They are saved in their own small database, so that wafer.db can be built again without losing them.

They are never used for training or for a score: most of these wafers belong to the test.
"""
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from wafer.common import ROOT

TABLES = """CREATE TABLE IF NOT EXISTS checks (
    wafer_id INTEGER PRIMARY KEY, decision TEXT NOT NULL, note TEXT NOT NULL, saw_answer INTEGER NOT NULL,
    model_answer TEXT NOT NULL, model_confidence REAL NOT NULL, model_version TEXT NOT NULL, checked_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen (wafer_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS second_round (wafer_id INTEGER PRIMARY KEY, decision TEXT NOT NULL, checked_at TEXT NOT NULL)"""


def place() -> Path:
    return Path(os.environ.get("WAFER_CHECKS") or ROOT / "data" / "my_checks.db")


def connect() -> sqlite3.Connection:
    place().parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(place(), timeout=5)
    con.row_factory = sqlite3.Row
    con.executescript(TABLES)
    return con


def now() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def read() -> list[dict]:
    """All decisions, the newest first."""
    if not place().is_file():
        return []
    with closing(connect()) as con:
        return [dict(r) for r in con.execute("SELECT * FROM checks ORDER BY checked_at DESC, wafer_id DESC")]


def save(wafer_id: int, decision: str, note: str, saw_answer: bool, answer: str, confidence: float, version: str) -> dict:
    """After the first decision, the answer of the model is shown. So a changed or repeated decision counts as "saw the answer"."""
    row = {"wafer_id": wafer_id, "decision": decision, "note": note, "saw_answer": int(saw_answer), "model_answer": answer,
           "model_confidence": confidence, "model_version": version, "checked_at": now()}
    with closing(connect()) as con, con:
        old = con.execute("SELECT decision, saw_answer FROM checks WHERE wafer_id = ?", [wafer_id]).fetchone()
        if old:
            row["saw_answer"] = old["saw_answer"] if old["decision"] == decision else 1
        elif con.execute("SELECT 1 FROM seen WHERE wafer_id = ?", [wafer_id]).fetchone():
            row["saw_answer"] = 1
        con.execute(f"INSERT OR REPLACE INTO checks ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    return row


def remove(wafer_id: int) -> bool:
    if not place().is_file():
        return False
    with closing(connect()) as con, con:
        con.execute("DELETE FROM second_round WHERE wafer_id = ?", [wafer_id])
        found = con.execute("DELETE FROM checks WHERE wafer_id = ?", [wafer_id]).rowcount > 0
        if found:
            con.execute("INSERT OR IGNORE INTO seen VALUES (?)", [wafer_id])
        return found


def mark_seen(wafer_id: int) -> None:
    """The person saw the answer of the model for this wafer, for example in its window."""
    with closing(connect()) as con, con:
        con.execute("INSERT OR IGNORE INTO seen VALUES (?)", [wafer_id])


def second_round() -> dict[int, str]:
    """The second decision for the same wafer. It shows if a person decides the same way twice."""
    if not place().is_file():
        return {}
    with closing(connect()) as con:
        return dict(con.execute("SELECT wafer_id, decision FROM second_round").fetchall())


def save_second(wafer_id: int, decision: str) -> None:
    with closing(connect()) as con, con:
        con.execute("INSERT OR REPLACE INTO second_round VALUES (?, ?, ?)", [wafer_id, decision, now()])
