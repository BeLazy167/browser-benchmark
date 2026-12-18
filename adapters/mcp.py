#!/usr/bin/env python3
"""MCP servers over stdio. Variants: playwright, playwright-lean, devtools, devtools-slim-off, crane.

    python3 adapters/mcp.py start playwright --out out/mcp-playwright
    python3 adapters/mcp.py flow playwright --out out/mcp-playwright
    python3 adapters/mcp.py stop playwright --out out/mcp-playwright

The driver does what an agent does with these servers: it takes a snapshot, finds the line for the element it
wants by role and name, and passes that line's reference to the next tool call.
"""
import os
import re
from pathlib import Path

import common
import mcp_session

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "tools" / "node_modules" / ".bin"


class Mcp:
    """Shared by both tool families; a subclass names the tools and reads the references."""

    command = []

    def start(self):
        self.client = mcp_session.StdioClient(self.command)
        self.last = ""

    def stop(self):
        self.client.stop()

    def shell(self):
        """An MCP server is reached as an MCP server: model_run.py hands the model this command."""
        return {"mcp": self.command}

    def call(self, name, arguments=None):
        text, is_error = self.client.call(name, arguments)
        if is_error:
            raise RuntimeError(f"{name}: {text[:400]}")
        return text

    def ref(self, role, name):
        """The reference of the element with this role and name: from the last snapshot, else from a new one."""
        for attempt in (0, 1):
            found = self.find_ref(self.last, role, name)
            if found:
                return found
            if attempt == 0:
                self.extra = self.snapshot()
        raise RuntimeError(f'no {role} named "{name}" in the snapshot')

    def wait_loaded(self):
        return ""  # these servers wait for the page after an action that navigates

    def readers(self):
        return ["snapshot"]

    def guide(self):
        """What an agent loads before its first call: the server's tool definitions."""
        import json
        return json.dumps(self.client.tools())

    def set_header(self, base, name, value):
        return False


class Playwright(Mcp):
    def __init__(self, variant):
        self.variant = variant
        self.command = [str(BIN / "playwright-mcp"), "--headless", "--isolated", "--executable-path", common.chrome()]
        if variant == "playwright-lean":
            # Two documented savings: no snapshot in action replies, and no image bytes in screenshot replies.
            self.command += ["--snapshot-mode", "none", "--image-responses", "omit"]

    def find_ref(self, text, role, name):
        found = re.search(r'^\s*- %s "%s"[^\n]*\[ref=(\w+)\]' % (re.escape(role), re.escape(name)), text, re.M)
        return found.group(1) if found else None

    def open(self, url):
        return self.call("browser_navigate", {"url": url})

    def snapshot(self):
        self.last = self.call("browser_snapshot")
        return self.last

    def click(self, role, name):
        return self.call("browser_click", {"element": name, "target": self.ref(role, name)})

    def fill(self, role, name, text):
        return self.call("browser_type", {"element": name, "target": self.ref(role, name), "text": text})

    def select(self, name, option):
        return self.call("browser_select_option", {"element": name, "target": self.ref("combobox", name), "values": [option]})

    def check(self, role, name):
        return self.call("browser_click", {"element": name, "target": self.ref(role, name)})

    def wait_text(self, text):
        return self.call("browser_wait_for", {"text": text})

    def screenshot(self, path):
        # The server writes only inside its own folder, so the file is made there and then moved.
        text = self.call("browser_take_screenshot", {"filename": "shot.png", "type": "png"})
        os.replace("shot.png", path)
        return text


class Devtools(Mcp):
    """chrome-devtools-mcp, and Crane, which serves the same tool names from its own engine."""

    def __init__(self, variant):
        self.variant = variant
        if variant == "crane":
            self.command = [os.environ.get("BENCH_CRANE_BIN", "crane"), "--mcp", "--isolated", "--no-page-id-routing", "--workspace=" + os.getcwd()]
        else:
            self.command = [str(BIN / "chrome-devtools-mcp"), "--headless", "--isolated", "--executablePath", common.chrome(), "--no-usage-statistics", "--no-pageIdRouting", "--workspace", os.getcwd()]

    def find_ref(self, text, role, name):
        found = re.search(r'uid=(\S+) %s "%s"' % (re.escape(role), re.escape(name)), text)
        return found.group(1) if found else None

    def open(self, url):
        return self.call("navigate_page", {"type": "url", "url": url})

    def snapshot(self):
        self.last = self.call("take_snapshot")
        return self.last

    def click(self, role, name):
        return self.call("click", {"uid": self.ref(role, name)})

    def fill(self, role, name, text):
        return self.call("fill", {"uid": self.ref(role, name), "value": text})

    def select(self, name, option):
        return self.call("fill", {"uid": self.ref("combobox", name), "value": option})

    def check(self, role, name):
        return self.call("click", {"uid": self.ref(role, name)})

    def wait_text(self, text):
        return self.call("wait_for", {"text": [text]})

    def screenshot(self, path):
        # The server writes only inside its own folder, so the file is made there and then moved.
        text = self.call("take_screenshot", {"filePath": "shot.png", "format": "png"})
        os.replace("shot.png", path)
        return text


def make(variant):
    return Playwright(variant) if variant.startswith("playwright") else Devtools(variant)


if __name__ == "__main__":
    common.main(make)
