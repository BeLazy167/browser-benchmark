#!/usr/bin/env python3
"""Chrome DevTools CLI. Reuse the selected page and the latest snapshot's UIDs."""
import argparse
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

import common

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "tools/devtools_cli/node_modules/.bin/chrome-devtools"


class DevToolsCLI:
    def __init__(self, variant):
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", type=Path, default=ROOT / "out" / f"devtools_cli-{variant}")
        self.work = parser.parse_known_args()[0].out.resolve() / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self.node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
        self.env = dict(os.environ, HOME=str(self.work), CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS="1",
                        CHROME_DEVTOOLS_SESSION_ID=uuid.uuid5(uuid.NAMESPACE_URL, self.work.as_uri()).hex)
        self.page_file = self.work / "page-id"
        self.last = ""

    def run(self, *args):
        result = subprocess.run([self.node, CLI, *args], cwd=self.work, env=self.env,
                                capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip())
        return result.stdout

    def start(self):
        self.run("start", "--headless", "--isolated", "--executablePath", common.chrome(),
                 "--no-usage-statistics", "--no-performance-crux", "--workspace", str(self.work.parent))  # the run's folder, as for the MCP server
        try:
            pages = self.run("list_pages")
            selected = re.search(r"^(\d+): .*\[selected\]", pages, re.M)
            if not selected:
                raise RuntimeError(pages)
            self.page_file.write_text(selected[1])
        except Exception:
            self.stop()
            raise

    def stop(self):
        self.run("stop")

    def open(self, url):
        self.page = self.page_file.read_text()
        self.last = ""
        return self.run("navigate_page", self.page, "--url", url)

    def snapshot(self):
        self.last = self.run("take_snapshot", self.page)
        return self.last

    def interact(self, command, role, name, *args):
        pattern = rf'^\s*uid=(\S+) {re.escape(role)} "{re.escape(name)}"'
        uid = re.search(pattern, self.last, re.M)
        extra = ""
        if not uid:
            extra = self.snapshot()
            uid = re.search(pattern, extra, re.M)
        if not uid:
            raise RuntimeError(f'No {role} named "{name}" in snapshot:\n{self.last}')
        return extra + self.run(command, self.page, uid[1], *args)

    def click(self, role, name):
        return self.interact("click", role, name)

    def fill(self, role, name, text):
        return self.interact("fill", role, name, text)

    def select(self, name, option):
        return self.fill("combobox", name, option)

    def check(self, role, name):
        return self.click(role, name)

    def wait_text(self, text):
        # CLI 1.17.0 omits the MCP wait_for tool. Count each snapshot read while waiting.
        deadline = time.monotonic() + 10
        replies = []
        while time.monotonic() < deadline:
            replies.append(self.snapshot())
            if text in self.last:
                return "".join(replies)
        raise TimeoutError(f"{text!r} missing from snapshot:\n{self.last}")

    def wait_loaded(self):
        return ""  # Navigation completes inside the click command.

    def screenshot(self, path):
        reply = self.run("take_screenshot", self.page, "--format", "png", "--filePath", "shot.png")
        os.replace(self.work / "shot.png", path)
        return reply

    def readers(self):
        return ["snapshot", "snapshot_verbose"]

    def snapshot_verbose(self):
        return self.run("take_snapshot", self.page, "--verbose")

    def set_header(self, base, name, value):
        return False


    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "chrome-devtools", "argv": [self.node, str(CLI)], "env": common.changed(self.env), "cwd": str(self.work)}

if __name__ == "__main__":
    common.main(DevToolsCLI, daemon=False)
