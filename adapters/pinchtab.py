#!/usr/bin/env python3
"""PinchTab CLI against its single-browser HTTP bridge. Use cli or full."""
import os
import re
import subprocess
import time
from pathlib import Path

import common

BIN = Path(__file__).resolve().parents[1] / "tools/pinchtab/pinchtab-linux-amd64"


class PinchTab:
    def __init__(self, variant):
        self.full = variant == "full"
        self.last = ""
        # Chrome's Unix socket needs a short temporary path even in a deep checkout.
        self.env = dict(os.environ, HOME=os.getcwd(), TMPDIR=f"/proc/{os.getpid()}/cwd",
                        XDG_CONFIG_HOME=os.getcwd(), XDG_CACHE_HOME=os.getcwd())

    def run(self, *args):
        result = subprocess.run([BIN, *args], env=self.env, capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    def start(self):
        if not Path(".pinchtab/config.json").exists():
            self.run("config", "init")
        for key, value in [("server.port", "8950"), ("browser.remoteDebuggingPort", "8951"),
                           ("browser.binary", common.chrome()), ("instanceDefaults.noRestore", "true")]:
            self.run("config", "set", key, value)
        self.bridge = subprocess.Popen([BIN, "bridge", "--port", "8950"], env=self.env)
        deadline = time.monotonic() + 20
        while self.bridge.poll() is None:
            try:
                self.run("health")
                return
            except RuntimeError:
                if time.monotonic() >= deadline:
                    self.stop()
                    raise
                time.sleep(.1)
        raise RuntimeError(f"PinchTab bridge exited with {self.bridge.returncode}")

    def stop(self):
        self.bridge.terminate()
        self.bridge.wait(timeout=20)

    def open(self, url):
        self.last = ""
        return self.run("nav", url)

    def snapshot(self):
        self.last = self.snapshot_full() if self.full else self.snapshot_interactive()
        return self.last

    def act(self, action, role, name, *args):
        pattern = rf'^(e\d+):{re.escape(role)} "{re.escape(name)}"'
        match = re.search(pattern, self.last, re.M)
        extra = ""
        if not match:
            extra = self.snapshot()
            match = re.search(pattern, self.last, re.M)
        if not match:
            raise RuntimeError(f'no {role} named "{name}" in PinchTab snapshot: {self.last[:1200]}')
        return extra + self.run(action, match[1], *args)

    def click(self, role, name):
        flags = ["--wait-nav"] if role == "link" else []
        result = self.act("click", role, name, *flags)
        self.last = ""
        return result

    def fill(self, role, name, text):
        return self.act("fill", role, name, text)

    def select(self, name, option):
        return self.act("select", "combobox", name, option)

    def check(self, role, name):
        return self.act("check", role, name)

    def wait_text(self, text):
        return self.run("wait", "--text", text)

    def wait_loaded(self):
        return self.run("wait", "--load", "ready-state")

    def screenshot(self, path):
        return self.run("screenshot", "--format", "png", "-o", path)

    def readers(self):
        other = "snapshot_interactive" if self.full else "snapshot_full"
        return ["snapshot", other, "snapshot_text", "snapshot_text_full", "snapshot_json",
                "snapshot_json_full", "text", "text_full", "html"]

    def snapshot_interactive(self):
        return self.run("snap")

    def snapshot_full(self):
        return self.run("snap", "--interactive=false")

    def snapshot_text(self):
        return self.run("snap", "--text")

    def snapshot_text_full(self):
        return self.run("snap", "--text", "--interactive=false")

    def snapshot_json(self):
        return self.run("snap", "--json")

    def snapshot_json_full(self):
        return self.run("snap", "--full")

    def text(self):
        return self.run("text")

    def text_full(self):
        return self.run("text", "--full")

    def html(self):
        return self.run("html")

    def set_header(self, base, name, value):
        # "set headers" applies to all requests in the tab, across origins.
        return False


if __name__ == "__main__":
    common.main(PinchTab)
