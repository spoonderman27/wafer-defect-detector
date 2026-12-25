"""Write the files for Power BI and Excel, and the Excel version of the idea register."""
import csv
import json
import sqlite3
import sys
from pathlib import Path

import xlsxwriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import lot_table  # noqa: E402
from wafer.common import CLASSES, REPORTS, ROOT  # noqa: E402

OUT = ROOT / "exports" / "powerbi"
FINAL = "(SELECT run_id FROM model_runs WHERE is_final = 1)"
FILES = {
    "fact_predictions.csv": f"""
        SELECT w.wafer_id, w.lot AS lot, w.label_id, p.answer_id, ROUND(p.confidence, 4) AS confidence,
               p.is_right, p.needs_check, w.dies, w.failed_dies, w.place,
               CASE WHEN p.confidence < 0.6 THEN 1 WHEN p.confidence < 0.8 THEN 2 WHEN p.confidence < 0.95 THEN 3 ELSE 4 END AS band_id
        FROM predictions p JOIN wafers w ON w.wafer_id = p.wafer_id AND w.split = 'test' WHERE p.run_id = {FINAL} ORDER BY w.wafer_id""",
    "dim_defect_type.csv": """
        SELECT defect_id, name AS defect_type, CASE WHEN name = 'none' THEN 0 ELSE 1 END AS is_defect,
               looks_like, often_linked_to, first_look FROM defect_types ORDER BY defect_id""",
    "dim_confidence_band.csv": """
        SELECT 1 AS band_id, 'Below 60%' AS band UNION ALL SELECT 2, '60 to 80%' UNION ALL SELECT 3, '80 to 95%'
        UNION ALL SELECT 4, '95% and more'""",
}


def write_csv(name: str, columns: list[str], rows) -> None:
    with open(OUT / name, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(columns)
        n = 0
        for row in rows:
            w.writerow(row)
            n += 1
    print(name, n)


def power_bi(con: sqlite3.Connection) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, sql in FILES.items():
        cur = con.execute(sql)
        write_csv(name, [d[0] for d in cur.description], cur)
    # One line for each lot of the test. All its wafers count here, also the ones without a label, so these numbers are larger
    # than the ones that can be counted in fact_predictions.csv. The dashboard makes the limits, so both always agree.
    tested = dict(con.execute("SELECT lot, COUNT(*) FROM wafers WHERE split = 'test' GROUP BY lot"))
    table = lot_table(10)
    chart, rows = {r["lot"]: r for r in table["lots"]}, []
    for lot, wafers, defects, checks, top, places, change, repeat_of in con.execute("""
            SELECT l.lot, l.wafers, l.defects, l.needs_check, d.name, l.same_places, l.change_after, l.repeat_of
            FROM lots l JOIN defect_types d ON d.defect_id = l.top_type_id ORDER BY CAST(SUBSTR(l.lot, 4) AS INTEGER)"""):
        c = chart.get(lot)
        rows.append([lot, int(lot[3:]), wafers, tested[lot], defects, round(defects / wafers, 4), checks, top, int(c is not None),
                     round(table["average"], 4), *((round(c["upper"], 4), int(c["unusual"]), int(c["shared"])) if c else (None, None, None)),
                     places, change, repeat_of])
    write_csv("dim_lot.csv", ["lot", "lot_number", "wafers", "test_wafers", "defects", "defect_share", "need_a_check", "most_common_pattern", "in_chart",
                              "average_share", "upper_limit", "above_limit", "one_shared_problem", "same_places_fail", "change_after_place", "repeat_of"], rows)


def styles(book):
    base = {"font_name": "Segoe UI", "font_size": 10, "valign": "top"}
    make = lambda **k: book.add_format(base | k)  # noqa: E731
    return {"title": make(font_size=16, bold=True), "note": make(font_color="#52636c", text_wrap=True),
            "head": make(bold=True, bottom=1, bottom_color="#8a9aa3", text_wrap=True), "text": make(),
            "wrap": make(text_wrap=True, bottom=1, bottom_color="#d5dde1"), "int": make(num_format="#,##0"),
            "pct": make(num_format="0.0%"), "f1": make(num_format="0.000"), "big": make(font_size=14, bold=True, num_format="#,##0"),
            "bigpct": make(font_size=14, bold=True, num_format="0.0%"), "bigf1": make(font_size=14, bold=True, num_format="0.000"),
            "link": make(font_color="#17567c", underline=1, text_wrap=True, bottom=1, bottom_color="#d5dde1")}


def summary(con: sqlite3.Connection) -> None:
    metrics = json.loads((REPORTS / "metrics.json").read_text(encoding="utf-8"))
    cells = con.execute(f"""SELECT w.label_id, p.answer_id, COUNT(*), SUM(p.needs_check) FROM predictions p
        JOIN wafers w ON w.wafer_id = p.wafer_id AND w.split = 'test' WHERE p.run_id = {FINAL} GROUP BY 1, 2""").fetchall()
    good = con.execute("SELECT SUM(dies), SUM(failed_dies) FROM wafers WHERE split = 'test'").fetchone()
    counts = {(a, b): (n, c) for a, b, n, c in cells}
    n_class, last = len(CLASSES), len(CLASSES) + 4
    # The results of the formulas are also stored, so a preview that cannot calculate shows the right numbers.
    table = [[counts.get((i, j), (0, 0))[0] for j in range(n_class)] for i in range(n_class)]
    rows, cols = [sum(r) for r in table], [sum(c) for c in zip(*table)]
    recall = [table[i][i] / rows[i] if rows[i] else 0 for i in range(n_class)]
    precision = [table[i][i] / cols[i] if cols[i] else 0 for i in range(n_class)]
    f1 = [2 * a * b / (a + b) if a + b else 0 for a, b in zip(recall, precision)]
    total, found = sum(rows), sum(cols[1:])
    checks = sum(c or 0 for _, c in counts.values())

    book = xlsxwriter.Workbook(ROOT / "exports" / "wafer_quality_summary.xlsx")
    s = styles(book)
    first, matrix, lot_page = book.add_worksheet("Summary"), book.add_worksheet("Answers and labels"), book.add_worksheet("Lots")
    for page in (first, matrix, lot_page):
        page.hide_gridlines(2)

    matrix.write(0, 0, "Label (row) and answer of the model (column)", s["title"])
    matrix.write(1, 0, "Number of test wafers. The diagonal is where both agree.", s["text"])
    matrix.write_row(3, 0, ["Label", *CLASSES, "All", "Found (recall)", "Right (precision)", "F1", "Need a check"], s["head"])
    for i, c in enumerate(CLASSES):
        r = i + 4
        matrix.write(r, 0, c, s["text"])
        for j in range(n_class):
            matrix.write_number(r, j + 1, counts.get((i, j), (0, 0))[0], s["int"])
        col = xlsxwriter.utility.xl_col_to_name(i + 1)
        me = f"{col}{r + 1}"
        matrix.write_formula(r, 10, f"=SUM(B{r + 1}:J{r + 1})", s["int"], rows[i])
        matrix.write_formula(r, 11, f"=IF(K{r + 1}=0,0,{me}/K{r + 1})", s["pct"], recall[i])
        matrix.write_formula(r, 12, f"=IF(SUM({col}5:{col}13)=0,0,{me}/SUM({col}5:{col}13))", s["pct"], precision[i])
        matrix.write_formula(r, 13, f"=IF(L{r + 1}+M{r + 1}=0,0,2*L{r + 1}*M{r + 1}/(L{r + 1}+M{r + 1}))", s["f1"], f1[i])
        matrix.write_number(r, 14, sum(counts.get((k, i), (0, 0))[1] or 0 for k in range(n_class)), s["int"])
    matrix.conditional_format(4, 1, last - 1, 9, {"type": "2_color_scale", "min_type": "num", "min_value": 0, "max_type": "num",
                                                       "max_value": 400, "min_color": "#ffffff", "max_color": "#9dbdd0"})
    matrix.write(14, 0, "The last column counts wafers with this answer (not this label) that need a check.", s["text"])
    matrix.set_column(0, 0, 14)
    matrix.set_column(1, 14, 11)
    matrix.freeze_panes(4, 1)

    first.write(0, 0, "Wafer quality summary", s["title"])
    first.write(1, 0, "Test wafers of the public WM-811K dataset. Only wafers with a label are here, so this is not the defect rate of a factory.", s["text"])
    blocks = [("Wafers checked", "='Answers and labels'!K5+SUM('Answers and labels'!K6:K13)", "big", total),
              ("With a defect pattern", "=SUM('Answers and labels'!C5:J13)/B4", "bigpct", found / total),
              ("Need a human check", "=SUM('Answers and labels'!O5:O13)", "big", checks),
              ("Same as the label (accuracy)", "=SUMPRODUCT(('Answers and labels'!A5:A13='Answers and labels'!B4:J4)*'Answers and labels'!B5:J13)/B4", "bigpct",
               sum(table[i][i] for i in range(n_class)) / total),
              ("Macro F1 (average of the 9 F1 scores)", "=AVERAGE('Answers and labels'!N5:N13)", "bigf1", sum(f1) / n_class),
              ("Good dies (die yield)", "=1-B11/B10", "bigpct", 1 - good[1] / good[0])]
    for i, (name, formula, style, value) in enumerate(blocks):
        first.write(3 + i, 0, name, s["text"])
        first.write_formula(3 + i, 1, formula, s[style], value)
    for r, name, value in ((9, "Dies on these wafers", good[0]), (10, "Failed dies on these wafers", good[1])):
        first.write(r, 0, name, s["text"])
        first.write_number(r, 1, value, s["int"])
    first.write(11, 0, f"Baseline macro F1 for comparison: {metrics['baseline']['test_macro_f1']:.3f} ({metrics['baseline']['name']})", s["text"])

    first.write_row(13, 0, ["Pattern found by the model", "Wafers", "Share", "Added up"], s["head"])
    order = sorted(range(1, n_class), key=lambda j: -sum(counts.get((i, j), (0, 0))[0] for i in range(n_class)))
    for k, j in enumerate(order):
        r, col = 14 + k, xlsxwriter.utility.xl_col_to_name(j + 1)
        first.write(r, 0, CLASSES[j], s["text"])
        first.write_formula(r, 1, f"=SUM('Answers and labels'!{col}5:{col}13)", s["int"], cols[j])
        first.write_formula(r, 2, f"=B{r + 1}/SUM(B$15:B$22)", s["pct"], cols[j] / found)
        first.write_formula(r, 3, f"=SUM(C$15:C{r + 1})", s["pct"], sum(cols[q] for q in order[:k + 1]) / found)
    chart = book.add_chart({"type": "column"})
    chart.add_series({"name": "Share of wafers with a defect", "categories": "=Summary!$A$15:$A$22",
                      "values": "=Summary!$C$15:$C$22", "fill": {"color": "#c9400b"}, "gap": 60})
    line = book.add_chart({"type": "line"})
    line.add_series({"name": "Added up", "categories": "=Summary!$A$15:$A$22", "values": "=Summary!$D$15:$D$22",
                     "line": {"color": "#17242b", "width": 2}, "marker": {"type": "circle", "size": 6, "fill": {"color": "#17242b"}}})
    chart.combine(line)
    chart.set_title({"name": "Pareto chart of defect patterns", "name_font": {"size": 12}})
    chart.set_y_axis({"num_format": "0%", "max": 1, "min": 0, "major_gridlines": {"visible": True, "line": {"color": "#d5dde1"}}})
    chart.set_legend({"position": "bottom"})
    chart.set_size({"width": 620, "height": 380})
    first.insert_chart("F3", chart)
    first.set_column(0, 0, 40)
    first.set_column(1, 3, 13)

    lot_page.write(0, 0, "Share of wafers with a defect, per lot (p-chart)", s["title"])
    lot_page.write(1, 0, "All wafers of the test lots with 10 or more wafers, in order of the lot number, not of time: the dataset has no dates. "
                         "Lots with the same wafers as another lot are left out. The last two columns are hints of the dashboard, not proven causes.", s["text"])
    table_ = lot_table(10)
    lots, average = table_["lots"], table_["average"]
    n = len(lots)
    end = n + 5
    lot_page.write(2, 0, "Average share", s["text"])
    lot_page.write_formula(2, 1, f"=SUM(C6:C{end})/SUM(B6:B{end})", s["pct"], average)
    lot_page.write_row(4, 0, ["Lot", "Wafers", "With a defect", "Share", "Upper limit", "Average", "Above the limit?", "Most common pattern",
                              "The same places fail?", "Change after place"], s["head"])
    answers = []
    for i, r_ in enumerate(lots):
        r, wafers, defects = i + 6, r_["wafers"], r_["defects"]
        answers.append("yes" if r_["unusual"] else "no")
        lot_page.write_row(r - 1, 0, [r_["lot"], wafers, defects], s["int"])
        lot_page.write_formula(r - 1, 3, f"=C{r}/B{r}", s["pct"], r_["rate"])
        lot_page.write_formula(r - 1, 4, f"=MIN(1,$B$3+3*SQRT($B$3*(1-$B$3)/B{r}))", s["pct"], r_["upper"])
        lot_page.write_formula(r - 1, 5, "=$B$3", s["pct"], average)
        lot_page.write_formula(r - 1, 6, f'=IF(OR(D{r}>E{r},C{r}=B{r}),"yes","no")', s["text"], answers[-1])
        lot_page.write(r - 1, 7, "" if r_["top_type"] == "none" else r_["top_type"], s["text"])
        lot_page.write(r - 1, 8, "yes" if r_["shared"] else "no", s["text"])
        if r_["change_after"] is not None:
            lot_page.write_number(r - 1, 9, r_["change_after"], s["int"])
    lot_page.autofilter(4, 0, end - 1, 9)
    # The chart shows the 60 neighbouring lots with the most lots above the limit.
    show = min(n, 60)
    a = 6 + max(range(n - show + 1), key=lambda k: answers[k:k + show].count("yes"))
    b = a + show - 1
    p_chart = book.add_chart({"type": "line"})
    for col, name, line_style, marker in (("D", "Share with a defect", {"none": True}, {"type": "circle", "size": 6, "fill": {"color": "#1f6f9f"}, "border": {"color": "#1f6f9f"}}),
                                          ("E", "Upper limit", {"color": "#17242b", "width": 1.5}, {"type": "none"}),
                                          ("F", "Average", {"color": "#52636c", "width": 1.25, "dash_type": "dash"}, {"type": "none"})):
        p_chart.add_series({"name": name, "categories": f"=Lots!$A${a}:$A${b}", "values": f"=Lots!${col}${a}:${col}${b}",
                            "line": line_style, "marker": marker})
    p_chart.set_title({"name": f"p-chart, {lots[a - 6]["lot"]} to {lots[b - 6]["lot"]}", "name_font": {"size": 12}})
    p_chart.set_y_axis({"num_format": "0%", "min": 0, "max": 1, "major_gridlines": {"visible": True, "line": {"color": "#d5dde1"}}})
    p_chart.set_x_axis({"interval_unit": 10})
    p_chart.set_legend({"position": "bottom"})
    p_chart.set_size({"width": 860, "height": 380})
    lot_page.insert_chart("L5", p_chart)
    lot_page.set_column(0, 9, 16)
    lot_page.freeze_panes(5, 0)
    book.close()
    print("wafer_quality_summary.xlsx", n, "lots")


def register() -> None:
    data = json.loads((ROOT / "app" / "ideas.json").read_text(encoding="utf-8"))
    columns = [("No.", "id", 5), ("Area", "area", 18), ("Quality problem", "problem", 34), ("AI idea", "idea", 36),
               ("Who uses it", "users", 20), ("Data needed", "data", 26), ("Tool", "tool", 14), ("Value", "value", 9),
               ("Effort", "effort", 9), ("Risk", "risk", 34), ("First small step", "first_step", 36),
               ("Public source", "source_name", 30), ("How strong is the evidence?", "evidence", 22)]
    book = xlsxwriter.Workbook(ROOT / "docs" / "AI_opportunity_register.xlsx")
    s = styles(book)
    page = book.add_worksheet("Register")
    page.hide_gridlines(2)
    page.write(0, 0, "AI opportunity register (example)", s["title"])
    page.write(1, 0, data["note"], s["text"])
    page.write(2, 0, f"All sources were opened on {data['opened']}. Use the filter arrows to sort by value or effort.", s["text"])
    for c, (head, _, width) in enumerate(columns):
        page.write(4, c, head, s["head"])
        page.set_column(c, c, width)
    for r, idea in enumerate(data["ideas"], 5):
        for c, (_, key, _) in enumerate(columns):
            if key == "source_name":
                page.write_url(r, c, idea["source"], s["link"], idea["source_name"])
            else:
                page.write(r, c, idea[key], s["wrap"])
    last = 4 + len(data["ideas"])
    page.autofilter(4, 0, last, len(columns) - 1)
    page.freeze_panes(5, 3)
    page.set_landscape()
    page.fit_to_pages(1, 0)
    count = book.add_worksheet("Value and effort")
    count.hide_gridlines(2)
    easy = [i for i in data["ideas"] if (i["value"], i["effort"]) == ("High", "Low")]
    count.write(0, 0, "How many ideas are in each box?", s["title"])
    count.write(1, 0, "No idea has high value and low effort at the same time, so start with medium value and low effort. The numbers are formulas on the first page." if not easy else "Start with high value and low effort. The numbers are formulas on the first page.", s["text"])
    count.write_row(3, 0, ["Value", "Low effort", "Medium effort", "High effort"], s["head"])
    for r, value in enumerate(("High", "Medium", "Low"), 4):
        count.write(r, 0, value, s["text"])
        for c, effort in enumerate(("Low", "Medium", "High"), 1):
            count.write_formula(r, c, f'=COUNTIFS(Register!$H$6:$H${last + 1},"{value}",Register!$I$6:$I${last + 1},"{effort}")', s["int"],
                                sum(i["value"] == value and i["effort"] == effort for i in data["ideas"]))
    count.set_column(0, 3, 16)
    book.close()
    print("AI_opportunity_register.xlsx", len(data["ideas"]), "ideas")


def main() -> None:
    con = sqlite3.connect(f"{(ROOT / 'wafer.db').as_uri()}?mode=ro", uri=True)
    power_bi(con)
    summary(con)
    con.close()
    register()


if __name__ == "__main__":
    main()
