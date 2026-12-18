#!/usr/bin/env python3
"""Stagehand's browse CLI, variant local. Every browser command forces managed-local mode."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

import common

CLI = Path(__file__).resolve().parents[1] / "tools/browse/node_modules/.bin/browse"


class Browse:
    def __init__(self, variant):
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", default="out", type=Path)
        self.work = parser.parse_known_args()[0].out.resolve() / "work"
        self.work.mkdir(exist_ok=True)
        # Resolve version-manager shims before isolating HOME.
        self.node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
        # Chrome creates a Unix socket under TMPDIR. Give the work directory a short name.
        self.temp = Path(common.sock_path("browse", variant)).with_suffix(".tmp")
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.work), CHROME_PATH=common.chrome(),
                        TMPDIR=str(self.temp), BROWSE_DAEMON_DIR=str(self.temp.parent),
                        BROWSE_LOAD_DOTENV="0", BROWSE_DISABLE_UPDATE_CHECK="1",
                        BROWSERBASE_TELEMETRY_DISABLED="1", BROWSE_SESSION="bench-browse-" + variant)
        self.tree = ""

    def run(self, *args):
        # stop operates on a named daemon and does not accept browser flags.
        flags = [] if args[0] == "stop" else ["--local"]
        result = subprocess.run([self.node, CLI, *args, *flags], cwd=self.work, env=self.env,
                                text=True, capture_output=True, timeout=60)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip())
        return result.stdout

    def start(self):
        self.temp.symlink_to(self.work, target_is_directory=True)
        try:
            return self.run("open", "about:blank", "--headless")
        except Exception:
            self.stop()
            raise

    def stop(self):
        output = self.run("stop")
        self.temp.unlink(missing_ok=True)
        return output

    def open(self, url):
        self.tree = ""
        return self.run("open", url)

    def snapshot(self):
        output = self.run("snapshot")
        self.tree = json.loads(output)["tree"]
        return output

    def act(self, command, role, name, *args):
        pattern = rf"\[(\d+-\d+)\] {re.escape(role)}: {re.escape(name)}(?: \[.*\])?$"
        match = re.search(pattern, self.tree, re.M)
        extra = ""
        if not match:
            extra = self.snapshot()
            match = re.search(pattern, self.tree, re.M)
        if not match:
            raise RuntimeError(f"No {role} named {name!r} in {self.tree}")
        return extra + self.run(command, "@" + match[1], *args)

    def click(self, role, name):
        return self.act("click", role, name)

    def fill(self, role, name, text):
        return self.act("fill", role, name, text)

    def select(self, name, option):
        return self.act("select", "select", name, option)

    check = click

    def wait_text(self, text):
        return self.run("wait", "selector", f'//*[contains(text(),{json.dumps(text)})]', "--state", "visible")

    def wait_loaded(self):
        return self.run("wait", "load", "load")

    def screenshot(self, path):
        return self.run("screenshot", "--type", "png", "--path", path)

    def readers(self):
        return ["snapshot", "snapshot_full", "text", "html", "markdown", "title", "url"]

    def snapshot_full(self):
        return self.run("snapshot", "--full")

    def text(self):
        return self.run("get", "text", "body")

    def html(self):
        return self.run("get", "html", "body")

    def markdown(self):
        return self.run("get", "markdown", "body")

    def title(self):
        return self.run("get", "title")

    def url(self):
        return self.run("get", "url")

    def guide(self):
        return (CLI.resolve().parents[1] / "skills/browse/SKILL.md").read_text()

    def set_header(self, base, name, value):
        return False


    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "browse", "argv": [self.node, str(CLI)], "tail": ["--local"], "env": self.env, "bare_env": True, "cwd": str(self.work)}

if __name__ == "__main__":
    common.main(Browse, daemon=False)
