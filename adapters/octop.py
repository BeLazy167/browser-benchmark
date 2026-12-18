#!/usr/bin/env python3
"""Octop Browser, variants observe and full. Keep BrowserSession alive for refs."""
import asyncio
import os
import re
import sys
from importlib.metadata import metadata
from pathlib import Path

import common

PYTHON = Path(__file__).resolve().parents[1] / "tools/octop/venv/bin/python"


class Octop:
    def __init__(self, variant):
        self.view = variant or "observe"
        self.last = ""

    def start(self):
        os.environ.update(BROWSER_USE_CHROME_BIN=common.chrome(), HOME=os.getcwd())
        from octop_browser import BrowserSession

        self.loop = asyncio.Runner()
        self.session = self.loop.run(BrowserSession.create(mode="headless"))

    def stop(self):
        try:
            self.loop.run(self.session.close(kill=True))
        finally:
            self.loop.close()

    def call(self, operation):
        result = self.loop.run(operation)
        if not result.success:
            raise RuntimeError(result.error or result.content)
        return result.content

    def open(self, url):
        self.last = ""
        return self.call(self.session.navigate(url))

    def snapshot(self):
        self.last = self.observe() if self.view == "observe" else self.full()
        return self.last

    def pattern(self, role, name):
        label = re.escape(name)
        if self.view == "observe":
            kind = {"textbox": "input:(?:text|email)", "combobox": "select",
                    "radio": "input:radio", "checkbox": "input:checkbox"}.get(role, role)
            # Octop includes the options in the enclosing label of a select.
            suffix = r'(?: [^"]*)?' if role == "combobox" else ""
            return rf'^[ *]\[(e\d+)\] {kind} "{label}{suffix}"'
        # Full trees put the label on its own line directly before the control.
        if role in ("link", "button"):
            tag = "a" if role == "link" else "button"
            return rf"<{tag} ref=(\w+)[^>]*> {label}$"
        control = {"textbox": r"input ref=(\w+)(?: type=(?:text|email))?",
                   "combobox": r"select ref=(\w+)",
                   "radio": r"input ref=(\w+) type=radio",
                   "checkbox": r"input ref=(\w+) type=checkbox"}[role]
        return rf"<label [^>]+> {label}(?: [^\n]*)?\n\s*<{control}>"

    def ref(self, role, name):
        pattern = self.pattern(role, name)
        match = re.search(pattern, self.last, re.M)
        extra = ""
        if not match:
            extra = self.snapshot()
            match = re.search(pattern, self.last, re.M)
        if not match:
            raise RuntimeError(f"No {role} named {name!r} in {self.last}")
        return extra, match[1]

    def click(self, role, name):
        extra, ref = self.ref(role, name)
        return extra + self.call(self.session.click(ref=ref))

    def fill(self, role, name, text):
        extra, ref = self.ref(role, name)
        return extra + self.call(self.session.fill(text=text, ref=ref))

    def select(self, name, option):
        extra, ref = self.ref("combobox", name)
        return extra + self.call(self.session.select(value=option, ref=ref))

    check = click

    def wait_text(self, text):
        return self.call(self.session.wait(text=text))

    def wait_loaded(self):
        return self.call(self.session.settle())

    def screenshot(self, path):
        return self.call(self.session.screenshot(path=path))

    def readers(self):
        other = "full" if self.view == "observe" else "observe"
        return ["snapshot", other, "minimal", "interactive", "structured", "observe_occluded", "observe_delta"]

    def full(self):
        return self.call(self.session.dom_tree(level="full"))

    def minimal(self):
        return self.call(self.session.dom_tree(level="minimal"))

    def interactive(self):
        return self.call(self.session.dom_tree(level="interactive"))

    def structured(self):
        return self.call(self.session.dom_tree(level="structured"))

    def observe(self):
        return self.call(self.session.observe())

    def observe_occluded(self):
        return self.call(self.session.observe(include_occluded=True))

    def observe_delta(self):
        return self.call(self.session.observe(delta=True))

    def guide(self):
        return metadata("octop-browser").get_payload()

    def set_header(self, base, name, value):
        return False


if __name__ == "__main__":
    if sys.argv[1:2] == ["__serve__"] and Path(sys.executable) != PYTHON:
        os.execv(PYTHON, [str(PYTHON), *sys.argv])
    common.main(Octop)
