#!/usr/bin/env python3
"""Playwright for Python. The default snapshot is the body's ARIA tree."""
import json
import os
import re
import sys
from pathlib import Path

import common

TOOL = Path(__file__).resolve().parents[1] / "tools" / "playwright_lib"


class Playwright:
    def __init__(self, variant):
        self.variant = variant or "chrome"

    def start(self):
        from playwright.sync_api import sync_playwright

        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(TOOL / "browsers")
        self.api = sync_playwright().start()
        try:
            if self.variant == "chrome":
                self.browser = self.api.chromium.launch(executable_path=common.chrome())
            else:
                engine = {"firefox": self.api.firefox, "webkit": self.api.webkit}[self.variant]
                self.browser = engine.launch()
            self.page = self.browser.new_page()
        except Exception:
            self.api.stop()
            raise

    def stop(self):
        try:
            self.browser.close()
        finally:
            self.api.stop()

    def open(self, url):
        self.page.goto(url)

    def snapshot(self):
        return self.page.locator("body").aria_snapshot()

    def snapshot_ai(self):
        return self.page.aria_snapshot(mode="ai")

    def snapshot_json(self):
        return json.dumps(self.page.aria_snapshot_json(), ensure_ascii=False, separators=(",", ":"))

    def inner_text(self):
        return self.page.locator("body").inner_text()

    def text_content(self):
        return self.page.locator("body").text_content()

    def html(self):
        return self.page.content()

    def readers(self):
        return ["snapshot", "snapshot_ai", "snapshot_json", "inner_text", "text_content", "html"]

    def click(self, role, name):
        self.page.get_by_role(role, name=name, exact=True).click()

    def fill(self, role, name, text):
        self.page.get_by_label(name, exact=True).fill(text)

    def select(self, name, option):
        self.page.get_by_role("combobox", name=name, exact=True).select_option(label=option)

    def check(self, role, name):
        self.page.get_by_role(role, name=name, exact=True).check()

    def wait_text(self, text):
        self.page.get_by_text(re.compile(re.escape(text))).wait_for(state="visible")

    def wait_loaded(self):
        self.page.wait_for_load_state("load")

    def screenshot(self, path):
        self.page.screenshot(path=path)

    def set_header(self, base, name, value):
        def scoped(route):
            # Follow redirects in the browser so a new origin gets a fresh routing decision.
            response = route.fetch(headers={name: value}, max_redirects=0)
            route.fulfill(response=response)

        self.page.route(base.rstrip("/") + "/**", scoped)
        return True


if __name__ == "__main__":
    # Only the long-lived driver needs the library. Keep the timed client on system Python.
    if sys.argv[1:2] == ["__serve__"] and Path(sys.prefix) != TOOL / "venv":
        python = TOOL / "venv/bin/python"
        os.execv(python, [str(python), *sys.argv])
    common.main(Playwright)
