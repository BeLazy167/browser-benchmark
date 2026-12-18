#!/usr/bin/env python3
"""agent-browser, one command per action. The variant picks the engine: chrome, lightpanda, obscura or firefox.

    python3 adapters/agent_browser.py flow chrome --base http://127.0.0.1:8931 --out out/ab-chrome
"""
import json
import os
import subprocess
import tempfile

import common


class AgentBrowser:
    def __init__(self, engine):
        self.engine = engine or "chrome"
        self.base = ["agent-browser", "--session", "bb-" + (engine or "chrome")]
        if self.engine != "chrome":
            self.base += ["--engine", self.engine]
            path = os.environ.get("BENCH_" + self.engine.upper() + "_BIN")
            if path:
                self.base += ["--executable-path", path]

    def run(self, *args, timeout=60, extra=()):
        done = subprocess.run([*self.base, *extra, *args], capture_output=True, text=True, timeout=timeout)
        if done.returncode != 0:
            raise RuntimeError(f"agent-browser {' '.join(args)[:80]}: {(done.stderr or done.stdout).strip()[:300]}")
        return done.stdout

    def start(self):
        self.run("open", "about:blank")

    def stop(self):
        subprocess.run([*self.base, "close"], capture_output=True, text=True, timeout=30)

    def open(self, url):
        return self.run("open", url)

    def snapshot(self):
        return self.run("snapshot")

    def click(self, role, name):
        return self.run("find", "role", role, "click", "--name", name, "--exact")

    def fill(self, role, name, text):
        return self.run("find", "label", name, "fill", text)

    def select(self, name, option):
        return self.run("select", f"[name={name.lower()}]", option, "--by", "label")

    def check(self, role, name):
        return self.run("find", "role", role, "check", "--name", name, "--exact")

    def wait_text(self, text):
        return self.run("wait", "--text", text)

    def wait_loaded(self):
        return self.run("wait", "--load", "load")

    def screenshot(self, path):
        return self.run("screenshot", path)

    def readers(self):
        return ["snapshot", "snapshot_interactive", "snapshot_compact", "read"]

    def guide(self):
        """What an agent loads before its first command: the tool's own core guide."""
        return subprocess.run(["agent-browser", "skills", "get", "core"], capture_output=True, text=True).stdout

    def snapshot_interactive(self):
        return self.run("snapshot", "-i")

    def snapshot_compact(self):
        return self.run("snapshot", "-c")

    def read(self):
        return self.run("read")

    def set_header(self, base, name, value):
        # A config file keeps the value off the command line; agent-browser scopes it to the opened origin.
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"headers": json.dumps({name: value})}, f)
        try:
            self.run("open", base + "/", extra=("--config", f.name))
        finally:
            os.unlink(f.name)
        return True

    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "agent-browser", "argv": self.base}


class Batched(AgentBrowser):
    """The same commands, sent in one `agent-browser batch` call up to each point where the flow reads the page.

    Actions that only change the page are queued. A snapshot or screenshot sends the queue plus itself, which is
    how an agent that already knows its next few steps would use the tool.
    """

    def __init__(self, engine):
        super().__init__("chrome")
        self.queue = []

    def later(self, *args):
        self.queue.append(list(args))
        return ""

    def flush(self, *last):
        commands, self.queue = self.queue + [list(last)], []
        done = subprocess.run([*self.base, "batch", "--bail"], input=json.dumps(commands), capture_output=True, text=True, timeout=120)
        if done.returncode != 0:
            raise RuntimeError(f"agent-browser batch: {(done.stderr or done.stdout).strip()[-300:]}")
        return done.stdout

    def stop(self):
        self.queue = []
        super().stop()

    def open(self, url):
        return self.later("open", url)

    def click(self, role, name):
        return self.later("find", "role", role, "click", "--name", name, "--exact")

    def fill(self, role, name, text):
        return self.later("find", "label", name, "fill", text)

    def select(self, name, option):
        return self.later("select", f"[name={name.lower()}]", option, "--by", "label")

    def check(self, role, name):
        return self.later("find", "role", role, "check", "--name", name, "--exact")

    def wait_text(self, text):
        return self.later("wait", "--text", text)

    def wait_loaded(self):
        return self.later("wait", "--load", "load")

    def snapshot(self):
        return self.flush("snapshot")

    def screenshot(self, path):
        return self.flush("screenshot", path)

    def snapshot_interactive(self):
        return self.flush("snapshot", "-i")

    def snapshot_compact(self):
        return self.flush("snapshot", "-c")

    def read(self):
        return self.flush("read")

    def set_header(self, base, name, value):
        return False  # measured on the unbatched variant


    def shell(self):
        return super().shell() | {"note": "Where the next step does not depend on a reply, send several commands in one call with `agent-browser batch`."}

if __name__ == "__main__":
    # agent-browser keeps its own background process, so the harness does not hold one for it.
    common.main(lambda variant: Batched(variant) if variant == "chrome-batch" else AgentBrowser(variant), daemon=False)
