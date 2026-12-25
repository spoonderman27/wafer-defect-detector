"""Run the questions in sql/queries.sql on wafer.db and print the answers."""
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def questions() -> list[tuple[str, str]]:
    text = (ROOT / "sql" / "queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- (\d+\. .*)$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = sqlite3.connect(f"{(ROOT / 'wafer.db').as_uri()}?mode=ro", uri=True)
    for title, sql in questions():
        cur = con.execute(sql)
        names = [d[0] for d in cur.description]
        rows = [[str(v) for v in r] for r in cur.fetchall()]
        width = [max(len(n), *(len(r[i]) for r in rows), 0) if rows else len(n) for i, n in enumerate(names)]
        print(f"\n{title}\n" + "  ".join(n.ljust(w) for n, w in zip(names, width)))
        for r in rows:
            print("  ".join(v.ljust(w) for v, w in zip(r, width)))
    con.close()


if __name__ == "__main__":
    main()
