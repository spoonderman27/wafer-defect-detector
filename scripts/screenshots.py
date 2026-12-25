"""Take a picture of every dashboard page in both sizes with the installed Edge browser, and look for common faults.

python scripts/screenshots.py http://127.0.0.1:8765 reports/screenshots
"""
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

SIZES = {"desktop": (1440, 900), "mobile": (390, 844)}
PAGES = {"1_overview": "overview", "2_lots": "lots", "3_one_lot": "lot?name=lot17964", "4_wafers": "wafers", "5_one_wafer": "wafers?answer=Donut&sort=sure",
         "6_check": "check?list=practice", "7_try_it": "try", "8_model": "quality", "9_ai_ideas": "ideas", "10_about": "about"}
READY = "main:not([aria-busy]) .page"
# The pages scroll inside a frame. For a picture of the whole page the frame must be as long as its content.
WHOLE = "html, body, .frame, .menu { height: auto !important; overflow: visible !important } main { overflow: visible !important }"
SMALL = """() => [...document.querySelectorAll('main *, dialog[open] *')].filter((e) =>
    e.children.length === 0 && e.textContent.trim() && e.getClientRects().length && parseFloat(getComputedStyle(e).fontSize) < 12).length"""


def prepare(page: Page, name: str) -> None:
    """Some pages are more interesting after one or two clicks."""
    if name == "5_one_wafer":
        page.locator("main [data-open]").first.click()
        page.wait_for_selector("dialog[open] canvas")
        page.locator("dialog [data-view=heat]").click()
    if name == "7_try_it":
        page.select_option("#example", "Scratch")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(400)


def main(address: str, folder: str) -> int:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for size, (w, h) in SIZES.items():
            phone = size == "mobile"
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if phone else 1, has_touch=phone, is_mobile=phone)
            page.set_default_timeout(10_000)
            page.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: problems.append(f"error: {e}"))
            page.on("request", lambda r: problems.append(f"outside request: {r.url}") if not r.url.startswith((address, "data:", "blob:")) else None)
            for name, route in PAGES.items():
                page.goto("about:blank")
                page.goto(f"{address}/#/{route}")
                page.wait_for_selector(READY)
                prepare(page, name)
                wide = page.evaluate("Math.max(document.scrollingElement.scrollWidth - innerWidth, main.scrollWidth - main.clientWidth)")
                if wide > 0:
                    problems.append(f"{size} {name}: page is {wide} px too wide")
                if small := page.evaluate(SMALL):
                    problems.append(f"{size} {name}: {small} texts smaller than 12 px")
                window = name == "5_one_wafer"
                if not window:
                    page.add_style_tag(content=WHOLE)
                    page.wait_for_timeout(150)
                page.screenshot(path=out / f"{size}_{name}.png", full_page=not window)
            page.close()
        browser.close()
    print("\n".join(sorted(set(problems))) or "no console errors, no outside requests, nothing too wide or too small")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
