"""Optional release checks. Run from project root with Chrome and Playwright."""
import csv
import json
import sys
import threading
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quantforge.dashboard import DashboardHandler

Path("screens").mkdir(exist_ok=True)
server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1440, "height": 1050})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto(f"http://127.0.0.1:{server.server_port}/")

    def download(selector):
        with page.expect_download() as event:
            page.click(selector)
        return event.value.path()

    try:
        assert page.is_disabled("#download")
        page.click("#sample")
        expect(page.locator("#status")).to_contain_text("Data loaded")
        page.select_option("#strategy", "ema_crossover_adx")
        page.click("#run")
        expect(page.locator("#count")).to_have_text("7")
        rows = list(csv.reader(download("#download").read_text().splitlines()))
        assert rows[0] == "entry_bar,exit_bar,side,entry,exit,pnl,reason".split(",")
        assert len(rows) == 8 and rows[1:] == sorted(rows[1:])
        assert abs(sum(float(r[5]) for r in rows[1:]) -
                   float(page.inner_text("#net").replace(",", ""))) < .006
        assert len(ET.parse(download("#excel")).getroot()) == 4
        config = download("#save")
        assert "csv" not in json.loads(config.read_text())["settings"]
        page.hover("#chart")
        assert page.inner_text("#probe")
        page.screenshot(path="screens/desktop.png", full_page=True)
        page.click("#theme")
        page.select_option("#view", index=3)
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path="screens/mobile.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.fill('[name="adx_min"]', "100")
        page.click("#run")
        expect(page.locator("#count")).to_have_text("0")
        assert page.is_disabled("#download")
        page.set_input_files("#restore", config)
        expect(page.locator("[name=adx_min]")).to_have_value("22")
        page.select_option("[name=confirm]", "both")
        page.fill("[name=trail]", "5")
        page.fill("[name=breakeven]", "3")
        page.click("#run")
        expect(page.locator("#runInfo")).to_contain_text("confirm both")
        assert page.pdf().startswith(b"%PDF")
        assert not errors, errors
    finally:
        print(page.inner_text("#status"), errors)
        page.screenshot(path="screens/last.png")
        browser.close()
server.shutdown()
