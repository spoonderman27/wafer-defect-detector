"""The dashboard in a real browser (Microsoft Edge): the version on the computer, and the iPhone app from the folder phone_app.

The iPhone app has its own answers (phone/source.js), so it must give the same ones as the server. These tests need the built files:
wafer.db, models/best.onnx and phone_app/. Without them they are skipped.
"""
import functools
import http.server
import json
import os
import random
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PHONE = Path(os.environ.get("WAFER_PHONE_APP") or ROOT / "docs")
READY = "main:not([aria-busy]) .page"
PAGES = ["overview", "lots", "lots?show=change", "lot?name=lot17964", "wafers", "wafers?answer=Donut", "check?list=practice", "try", "quality", "ideas", "about"]
DESKTOP, IPHONE = {"viewport": {"width": 1280, "height": 720}}, {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}


os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / "data" / "browsers"))       # the Safari engine is saved in the project
SAVED = {}        # the file with the checks of the test server


@pytest.fixture(scope="module")
def engines():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        yield p


def started(engine, why: str, **how):
    from playwright.sync_api import Error
    try:
        return engine.launch(**how)
    except Error:
        pytest.skip(why)


@pytest.fixture(scope="module")
def browser(engines):
    b = started(engines.chromium, "Microsoft Edge is not installed", channel="msedge")
    yield b
    b.close()


@pytest.fixture(scope="module")
def safari(engines):
    """WebKit, the engine of Safari. Every browser on an iPhone uses it. It is not the same as a real iPhone."""
    b = started(engines.webkit, "WebKit is not installed (README.md says how)")
    yield b
    b.close()


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The real server on a free port, with its own empty file for the checks of a person."""
    if not Path(os.environ.get("WAFER_DB") or ROOT / "wafer.db").is_file():
        pytest.skip("wafer.db is not built")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    SAVED["file"] = tmp_path_factory.mktemp("checks") / "checks.db"
    env = os.environ | {"WAFER_CHECKS": str(SAVED["file"])}
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT), "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env)
    base = f"http://127.0.0.1:{port}/"
    for _ in range(300):
        try:
            urllib.request.urlopen(f"{base}api/health", timeout=2).read()
            break
        except OSError:
            assert p.poll() is None, "the server stopped"
            time.sleep(0.1)
    yield base
    p.terminate()
    p.wait()


def calm(page):
    """The page Check takes no click for half a second after the buttons changed (double click)."""
    page.wait_for_selector("#ask [data-choice]:enabled, #ask #undo")
    page.wait_for_timeout(550)


def closed(page):
    """A window is closed. This is also one step back in the history, and Safari does it a moment later."""
    page.wait_for_function("() => !document.querySelector('dialog[open]') && !history.state?.wafer && !history.state?.words")


def forget_checks() -> None:
    """All tests use the same server, so each one starts without saved checks and without a memory of what was seen."""
    if SAVED["file"].is_file():
        with closing(sqlite3.connect(SAVED["file"])) as con, con:
            for table in ("checks", "seen", "second_round"):
                con.execute(f"DELETE FROM {table}")


class Files(http.server.SimpleHTTPRequestHandler):
    extensions_map = http.server.SimpleHTTPRequestHandler.extensions_map | {".js": "text/javascript", ".mjs": "text/javascript"}

    def log_message(self, *args):
        pass


def web_space(folder: Path):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=folder))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://localhost:{s.server_port}/"


@pytest.fixture(scope="module")
def phone():
    if not (PHONE / "index.html").is_file():
        pytest.skip("phone_app is not built (scripts/13_phone_app.py)")
    s, base = web_space(PHONE)
    yield base
    s.shutdown()


@pytest.fixture
def visit(browser):
    """Opens a page and collects every error of the browser. At the end there must be none."""
    open_, problems = [], []

    def start(base, size, engine=browser, **more):
        c = engine.new_context(**size, **more)
        open_.append(c)
        c.add_init_script("Navigator.prototype.canShare = undefined")       # save files as downloads, not in the share window
        g = c.new_page()
        g.on("console", lambda m: problems.append(m.text) if m.type in ("error", "warning") else None)
        g.on("pageerror", lambda e: problems.append(str(e)))
        g.on("request", lambda r: problems.append(f"outside request: {r.url}") if not r.url.startswith((base, "blob:", "data:")) else None)
        g.goto(base)
        g.wait_for_selector(READY)
        return g

    yield start
    for c in open_:
        c.close()
    assert problems == []


def to(g, address: str) -> None:
    g.evaluate("(a) => { location.hash = `#/${a}`; }", address)
    g.wait_for_function("(p) => document.querySelector(`main:not([aria-busy]) .page.${p}`) && document.getElementById('main').dataset.address === location.hash", arg=address.split("?")[0])


@pytest.mark.parametrize("width, height", [(360, 740), (390, 844), (844, 390), (820, 1180), (1280, 720), (1920, 1080)])
def test_every_page_fits_on_the_screen(server, visit, width, height):
    g = visit(server, {"viewport": {"width": width, "height": height}})
    for address in PAGES:
        to(g, address)
        wide = g.evaluate("[document.scrollingElement.scrollWidth - innerWidth, main.scrollWidth - main.clientWidth]")
        assert max(wide) <= 0, f"{address} is wider than the screen: {wide}"


@pytest.mark.parametrize("engine", ["browser", "safari"])
@pytest.mark.parametrize("where", ["server", "phone"])
def test_windows_and_the_way_back(engine, where, request, visit):
    """Links in the windows, Back, and "‹ Lots". Safari and Edge handle the history in different ways."""
    g = visit(request.getfixturevalue(where), IPHONE, engine=request.getfixturevalue(engine))
    address = lambda: g.evaluate("location.hash")      # noqa: E731

    # A link in the window of a wafer opens the page and closes the window. Back goes to the list, without the window.
    for link, page in (("#/lot?", ".page.lot"), ("#/check?", ".page.check")):
        to(g, "wafers?answer=Donut")
        g.click("main [data-open] >> nth=1")
        g.click(f"dialog[open] a[href^='{link}']")
        g.wait_for_selector(f"main:not([aria-busy]) {page}")
        assert address().startswith(link) and not g.query_selector("dialog[open]")
        g.go_back()
        g.wait_for_selector("main:not([aria-busy]) .page.wafers")
        assert address() == "#/wafers?answer=Donut" and not g.query_selector("dialog[open]")

    # Back closes the word list and stays on the page. Its link to the page About works.
    g.click("#words")
    g.wait_for_selector("#words-dialog[open]")
    g.go_back()
    g.wait_for_selector("#words-dialog:not([open])", state="attached")
    assert address() == "#/wafers?answer=Donut"
    g.click("#words")
    g.click("#words-dialog a")
    g.wait_for_selector("main:not([aria-busy]) .page.about")
    assert not g.query_selector("dialog[open]")

    # "‹ Lots" opens the list as it was left: the same choice, the same number of rows, the same place
    to(g, "lots?show=shared")
    g.click("#all")
    g.wait_for_function("() => document.querySelectorAll('#rows li').length === 30")
    g.evaluate("main.scrollTo(0, 1200)")
    g.wait_for_timeout(200)
    g.click("#rows li >> nth=20")
    g.wait_for_selector("main:not([aria-busy]) .page.lot")
    g.click("#back")
    g.wait_for_selector("main:not([aria-busy]) .page.lots")
    assert address() == "#/lots?show=shared" and g.locator("#rows li").count() == 30
    assert g.evaluate("main.scrollTop") > 600


@pytest.mark.parametrize("where, size, engine", [("server", DESKTOP, "browser"), ("server", IPHONE, "browser"), ("phone", IPHONE, "browser"), ("phone", IPHONE, "safari")],
                         ids=["computer", "phone in the Wi-Fi", "iPhone app", "iPhone app in the Safari engine"])
def test_a_visitor_can_do_everything(where, size, engine, request, visit, tmp_path):
    small = size is IPHONE
    if where == "server":
        request.getfixturevalue("server")
        forget_checks()
    g = visit(request.getfixturevalue(where), size, engine=request.getfixturevalue(engine), accept_downloads=True)

    # From the overview to the wafers of one pattern, and take the filter away again
    if small:
        g.click(".page.overview a[href*='answer=Donut']")
    else:
        g.click(".page.overview [data-tip^='Donut']")
    g.wait_for_selector(".page.wafers .gallery")
    assert "answer=Donut" in g.url
    donuts = g.text_content(".page.wafers [role=status] strong")
    with g.expect_download() as d:
        g.click("#csv")
    assert len(Path(d.value.path()).read_text(encoding="utf-8-sig").splitlines()) == int(donuts.split()[0]) + 1
    g.click(".chips [data-off=answer]")
    g.wait_for_function("(old) => document.querySelector('main:not([aria-busy]) .page.wafers [role=status] strong')?.textContent !== old", arg=donuts)

    # A wafer window: next wafer, heatmap, close. The page behind stays where it was.
    g.click(".gallery [data-open]")
    first = g.text_content("#wafer-title")
    g.wait_for_selector("#wafer-dialog .bars")
    g.click("[data-view=heat]")
    assert "Dark blue" in g.text_content("#view-note")
    g.click("[data-go=on]")
    g.wait_for_function("(t) => document.getElementById('wafer-title').textContent !== t", arg=first)
    g.go_back()
    g.wait_for_selector("#wafer-dialog", state="hidden")
    assert "#/wafers" in g.url

    # Search a lot, open it, look at one pattern, copy the text, save the file, go back
    to(g, "lots")
    box = ".page.lots [name=find]" if small else "#find-top [name=find]"
    g.fill(box, "45634")
    g.click(".found:not([hidden]) a")
    g.wait_for_selector(".page.lot .places canvas")
    assert g.text_content("#title") == "lot45634"
    g.click(".answers button >> nth=0")
    assert g.locator(".places .dim").count() > 0
    with g.expect_download() as d:
        g.click(".page.lot #csv")
    assert d.value.suggested_filename == "lot45634.csv"
    g.click(".page.lot #copy")
    g.wait_for_selector("#toast.on")
    g.go_back()
    g.wait_for_selector(".page.lots")

    # Check wafers: decide, write a note, undo, decide again, go on. The decision is still there after a new start.
    to(g, "check?list=practice")
    calm(g)
    g.click("[data-choice=Donut]")
    g.wait_for_selector("#note")
    assert "You: Donut" in g.text_content("#ask h2")
    g.wait_for_selector("#mine:has-text('named the pattern of 1 wafer')")
    g.fill("#note", "=1+1, a ring")
    g.press("#note", "Tab")
    g.wait_for_selector("#toast:has-text('note is saved')")
    g.fill("#note", "typed just before Undo")
    calm(g)
    g.click("#undo")
    g.wait_for_selector("[data-choice=Loc]")
    assert g.text_content("#where") == "0 of 90 checked"
    g.wait_for_selector("#mine:has-text('Your checks: 0')")
    assert g.evaluate("document.activeElement.textContent") == "What do you see?"
    calm(g)
    g.click("[data-choice='not sure']")
    g.wait_for_selector("#next")
    calm(g)
    g.dblclick("#next")                 # the second click must not choose a pattern
    g.wait_for_selector("[data-choice=Loc]")
    calm(g)
    assert g.text_content("#where") == "1 of 90 checked"
    if small:
        g.click("[data-choice=Loc]")
    else:
        g.keyboard.press("6")
    g.wait_for_selector("#next")
    g.reload()
    g.wait_for_selector("[data-choice=Loc]")
    assert g.text_content("#where") == "2 of 90 checked"
    g.wait_for_selector("#mine:has-text('named the pattern of 1 wafer')")       # "not sure" came after Undo, so it does not count
    g.select_option("[name=list]", "again")
    g.wait_for_selector("#ask:has-text('You have 1')")
    g.select_option("[name=list]", "no-label")
    g.wait_for_selector("[data-choice=Loc]")
    g.select_option("[name=list]", "practice")
    g.wait_for_selector("#where:has-text('2 of 90 checked')")
    with g.expect_download() as d:
        g.click("#mine #csv")
    rows = Path(d.value.path()).read_text(encoding="utf-8-sig").splitlines()
    assert [r.split(",")[3] for r in rows[1:]] == ["Loc", "not sure"]

    # Change it in the window of the wafer: the note stays, and Undo brings the first decision back
    g.click(".my-list [data-open] >> nth=0")
    g.click("#wafer-dialog a[href^='#/check?wafer=']")
    g.wait_for_selector("[data-choice=Donut]")
    calm(g)
    g.click("[data-choice=Donut]")
    g.wait_for_selector("#undo")
    calm(g)
    g.click("#undo")
    g.wait_for_selector("#toast:has-text('first decision is back: Loc')")
    # Delete in the window: the page behind knows it
    g.click(".my-list [data-open] >> nth=0")
    g.click("#wafer-dialog button:has-text('Delete')")
    g.wait_for_selector("#mine:has-text('Your checks: 1')", state="attached")
    g.keyboard.press("Escape")
    closed(g)

    # Draw a scratch, undo it, take an example, save it as a file and open the file again
    to(g, "try")
    g.wait_for_selector("#out .answer")
    b = g.locator("#board").bounding_box()
    before = g.evaluate("document.getElementById('board').toDataURL()")
    g.mouse.move(b["x"] + b["width"] * 0.3, b["y"] + b["height"] * 0.3)
    g.mouse.down()
    g.mouse.move(b["x"] + b["width"] * 0.7, b["y"] + b["height"] * 0.7, steps=6)
    g.mouse.up()
    assert g.evaluate("document.getElementById('board').toDataURL()") != before
    g.click(".page.try #undo")
    assert g.evaluate("document.getElementById('board').toDataURL()") == before
    g.select_option("#example", "Edge-Ring")
    g.wait_for_selector("#out .answer:has-text('Edge-Ring')")
    g.click("summary:has-text('Open or save')")
    with g.expect_download() as d:
        g.click(".page.try #save")
    d.value.save_as(tmp_path / "map.csv")
    g.click("#empty")
    g.wait_for_selector("#out .answer:not(:has-text('Edge-Ring'))")
    g.set_input_files("#file", tmp_path / "map.csv")
    g.wait_for_selector("#out .answer:has-text('Edge-Ring')")
    (tmp_path / "bad.csv").write_text("1,2,3\n1,2\n")
    g.set_input_files("#file", tmp_path / "bad.csv")
    g.wait_for_selector("#toast:has-text('needs 10 to 220 rows')")

    # Guess a real wafer
    g.click("#real")
    g.click("[data-guess=Center]")
    g.wait_for_selector("#next-guess")
    assert "After 1 wafer" in g.text_content("#out")

    # The words, and the model gives the saved answers on this device
    g.click("#words")
    g.wait_for_selector("#words-dialog[open]")
    g.keyboard.press("Escape")
    closed(g)
    to(g, "about")
    g.click("#test")
    g.wait_for_selector("#result:text-matches('Good|Problem')")
    assert "All 20 answers are the same" in g.text_content("#result")


@pytest.mark.parametrize("engine", ["browser", "safari"])
def test_try_again_works_after_a_broken_connection(engine, request, phone):
    c = request.getfixturevalue(engine).new_context(**IPHONE, service_workers="block")
    g = c.new_page()
    g.route("**/data/wafers.bin*", lambda r: r.abort())
    g.goto(phone)
    g.wait_for_selector("main button:has-text('Try again')")
    g.unroute("**/data/wafers.bin*")
    g.click("main button:has-text('Try again')")
    g.wait_for_selector("main:not([aria-busy]) .page.overview")
    c.close()


def test_the_iphone_app_works_without_internet(browser):
    if not (PHONE / "index.html").is_file():
        pytest.skip("phone_app is not built (scripts/13_phone_app.py)")
    s, base = web_space(PHONE)
    c = browser.new_context(**IPHONE)
    g = c.new_page()
    g.goto(base)
    g.evaluate("navigator.serviceWorker.ready.then(() => true)")
    s.shutdown()
    s.server_close()
    g.reload()                          # the web space is gone now
    g.wait_for_selector(READY)
    to(g, "wafers?answer=Scratch")
    g.click(".gallery [data-open]")
    g.wait_for_selector("#wafer-dialog .bars")
    c.close()


# ---- The same questions to the server and to the iPhone app ----
def differences(a, b, at="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        return [f"{at}.{k} is missing" for k in a.keys() ^ b.keys()] + [x for k in a.keys() & b.keys() for x in differences(a[k], b[k], f"{at}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        return [f"{at}: {len(a)} and {len(b)} items"] if len(a) != len(b) else [x for i, (v, w) in enumerate(zip(a, b)) for x in differences(v, w, f"{at}[{i}]")]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        near = 0.005 if ".probabilities" in at or at == ".confidence" else 0.02 if ".heat" in at else 1e-6      # the phone has a smaller copy of the model
        return [] if abs(a - b) <= near else [f"{at}: {a} and {b}"]
    return [] if a == b else [f"{at}: {str(a)[:60]} and {str(b)[:60]}"]


def test_the_iphone_app_gives_the_same_answers(server, phone, visit):
    g = visit(phone, IPHONE)
    forget_checks()

    def on_phone(path, method="GET", body=None):
        return g.evaluate("""async ([path, method, body]) => {
            const { api } = await import(new URL("static/js/source.js", document.baseURI).href);
            try { return await api(path, { method, body: body ?? undefined }); } catch (e) { return { error: e.message }; }
        }""", [path, method, body])

    def on_server(path, method="GET", body=None):
        r = urllib.request.Request(f"{server}api/{path.replace(' ', '%20')}", json.dumps(body).encode() if body else None, {"Content-Type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(r) as f:
                return json.loads(f.read()) if "json" in f.headers["Content-Type"] else f.read().decode()
        except urllib.error.HTTPError as e:
            return {"error": json.loads(e.read())["detail"]}

    def compare(*question, without=()):
        a, b = on_server(*question), on_phone(*question)
        for x in without:
            a.pop(x, None), b.pop(x, None)
        found = differences(a, b)
        assert not found, f"{question}: {found[:5]}"
        return a

    compare("about", without=("phone_app", "wafers"))
    lots = [x["lot"] for x in compare("lots?smallest=2")["lots"]]
    r = random.Random(4)
    unsure = compare("queue")["ids"]
    for path in ["summary", "quality", "ideas", "lots", "queue?kind=practice", "queue?kind=sure", "queue?kind=no-label", "queue?kind=again", "lots?smallest=25", "queue?kind=lot&lot=lot45634", "checks", "checks.csv",
                 "wafers", "wafers?page=2", "wafers?page=9999", "wafers?answer=Donut&sort=sure", "wafers?answer=any-defect&result=wrong",
                 "wafers?label=any-defect&answer=none&check=no", "wafers?label=Scratch&result=right&sort=fails", "wafers?check=yes&sort=id",
                 "wafers?low=0.5&high=0.8", "wafers?lot=45634", "wafers?lot=Lot 2992&sort=id", "wafers?answer=Banana",
                 "wafers.csv?answer=Near-full&sort=sure", "wafers.csv?label=Donut&result=wrong", "find?text=45634", "find?text=wafer 685612",
                 "find?text=lot 45634", "find?text=abc", "find?text=0", "lots/nothing", "wafers/5",
                 *(f"lots/{x}" for x in [*r.sample(lots, 10), "45634", "lot17964"]), *(f"wafers/{i}" for i in r.sample(unsure, 15))]:
        compare(path)
    w = on_server(f"wafers/{unsure[0]}")
    compare("predict", "POST", {k: w[k] for k in ("rows", "cols", "cells")})
    for i, decision in enumerate(["Loc", "two patterns", "none", "Banana"]):
        body = {"wafer_id": unsure[i], "decision": decision, "note": ' a "b", c ' if i else "=1+1", "saw_answer": bool(i)}
        compare("checks", "POST", body, without=("checked_at",))
        time.sleep(0.002)               # so that the times are different
    a, b = on_server("checks"), on_phone("checks")
    for x in a["items"] + b["items"]:
        del x["checked_at"]
    assert differences(a, b) == []
    a, b = ([line.rsplit(",", 1)[0] for line in ask("checks.csv").splitlines()] for ask in (on_server, on_phone))
    assert a == b and "'=1+1" in a[-1]
    compare(f"checks/{unsure[0]}", "DELETE")
    compare(f"checks/{unsure[0]}", "DELETE")
    compare("checks", "POST", {"wafer_id": unsure[0], "decision": "Loc"}, without=("checked_at",))            # deleted before, so the answer was seen
    compare("checks", "POST", {"wafer_id": unsure[1], "decision": "Loc", "note": ""}, without=("checked_at",))
    compare("checks", "POST", {"wafer_id": unsure[9], "decision": "Loc", "second": True})
    for i in compare("queue?kind=practice")["ids"][:20]:
        compare("checks", "POST", {"wafer_id": i, "decision": "Center"}, without=("checked_at",))
        time.sleep(0.002)
    for i in compare("queue?kind=again")["ids"][:3]:
        compare("checks", "POST", {"wafer_id": i, "decision": "none", "second": True}, without=("checked_at",))
    compare("queue?kind=again")
    a, b = on_server("checks"), on_phone("checks")
    for x in a["items"] + b["items"]:
        del x["checked_at"]
    assert differences(a, b) == [] and a["twice"] == 3 and a["same_twice"] == 0
