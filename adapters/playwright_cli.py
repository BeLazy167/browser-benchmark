#!/usr/bin/env python3
"""Playwright CLI. Use exact role locators and read the YAML linked by snapshot."""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

import common

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "tools/playwright_cli/node_modules/.bin/playwright-cli"


def locator(role, name):
    return f"getByRole({json.dumps(role)}, {{ name: {json.dumps(name)}, exact: true }})"


class PlaywrightCLI:
    def __init__(self, variant):
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", type=Path, default=ROOT / "out" / f"playwright_cli-{variant}")
        self.work = parser.parse_known_args()[0].out.resolve() / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self.node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
        self.env = dict(os.environ, HOME=str(self.work), XDG_CACHE_HOME=str(self.work))

    def run(self, *args):
        result = subprocess.run([self.node, CLI, "-s=benchmark", *args], cwd=self.work, env=self.env,
                                capture_output=True, text=True, timeout=60)
        if result.returncode or result.stdout.startswith("### Error"):
            raise RuntimeError((result.stderr or result.stdout).strip())
        return result.stdout

    def start(self):
        config = {"browser": {"browserName": "chromium", "launchOptions": {
            "headless": True, "executablePath": common.chrome()}}}
        (self.work / "config.json").write_text(json.dumps(config))
        self.run("open", "--config=config.json")

    def stop(self):
        self.run("close")

    def open(self, url):
        return self.run("goto", url)

    def snapshot(self, *options):
        reply = self.run("snapshot", "--filename=page.yml", *options)
        return reply + (self.work / "page.yml").read_text()

    def click(self, role, name):
        return self.run("click", locator(role, name))

    def fill(self, role, name, text):
        return self.run("fill", locator(role, name), text)

    def check(self, role, name):
        return self.run("check", locator(role, name))

    def select(self, name, option):
        return self.run("select", locator("combobox", name), option)

    def wait_text(self, text):
        deadline = time.monotonic() + 10
        replies = []
        while time.monotonic() < deadline:
            result = self.run("find", "--regex=" + re.escape(text))
            replies.append(result)
            if re.search(r"^Found [1-9]", result, re.M):
                return "".join(replies)
        raise TimeoutError(result)

    def wait_loaded(self):
        return ""  # Playwright waits for navigation after a click.

    def screenshot(self, path):
        reply = self.run("screenshot", "--filename=shot.png")
        os.replace(self.work / "shot.png", path)
        return reply

    def readers(self):
        return ["snapshot", "snapshot_depth_4", "snapshot_boxes"]

    def snapshot_depth_4(self):
        return self.snapshot("--depth=4")

    def snapshot_boxes(self):
        return self.snapshot("--boxes")

    def set_header(self, base, name, value):
        self.run("route", base.rstrip("/") + "/**", f"--header={name}: {value}")
        return True


    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "playwright-cli", "argv": [self.node, str(CLI), "-s=benchmark"], "env": common.changed(self.env), "cwd": str(self.work)}

if __name__ == "__main__":
    common.main(PlaywrightCLI, daemon=False)
