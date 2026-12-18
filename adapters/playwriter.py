#!/usr/bin/env python3
"""Playwriter CLI using its bundled extension and a private foreground relay."""
import json
import os
import re
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import common

CLI = Path(__file__).resolve().parents[1] / "tools/playwriter/node_modules/playwriter/bin.js"
PORT = 8955  # The extension compiles this in. See tools/playwriter/lock.json.


class Playwriter:
    def __init__(self, variant):
        # Resolve version-manager shims before isolating the tool's home directory.
        node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
        self.cli = [node, CLI]
        self.env = dict(os.environ, HOME=os.getcwd(), XDG_CACHE_HOME=os.getcwd(), XDG_CONFIG_HOME=os.getcwd(),
                        TMPDIR=f"/proc/{os.getpid()}/cwd", PLAYWRITER_PORT=str(PORT), PLAYWRITER_HOST="127.0.0.1")
        self.browser_pid = self.session = None

    def run(self, *args):
        result = subprocess.run([*self.cli, *args], env=self.env, capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    def execute(self, code):
        return self.run("-s", self.session, "-e", code)

    def start(self):
        self.relay = subprocess.Popen([*self.cli, "serve", "--host", "127.0.0.1"], env=self.env)
        try:
            deadline = time.monotonic() + 15
            while self.relay.poll() is None:
                with socket.socket() as sock:
                    if sock.connect_ex(("127.0.0.1", PORT)) == 0:
                        break
                if time.monotonic() >= deadline:
                    raise TimeoutError("Playwriter relay did not start")
                time.sleep(.1)
            else:
                raise RuntimeError(f"Playwriter relay exited with {self.relay.returncode}")
            started = self.run("browser", "start", common.chrome(), "--headless", "--user-data-dir", "profile")
            print(started, flush=True)
            self.browser_pid = int(re.search(r"Browser started \(pid (\d+)\)", started)[1])
            if "extension connected to the relay" not in started:
                raise RuntimeError(started)
            created = self.run("session", "new", "--tab-group", "benchmark")
            self.session = re.search(r"Session (\d+) created", created)[1]
            # This is a private headless Chrome. The extension creates inactive
            # tabs, where Chrome can suspend painting and time out screenshots.
            self.execute("state.page = await context.newPage(); await state.page.bringToFront()")
        except Exception:
            self.stop()
            raise

    def stop(self):
        try:
            if self.session:
                try:
                    self.execute("await state.page.close()")
                finally:
                    self.run("session", "delete", self.session)
        finally:
            if self.browser_pid and Path(f"/proc/{self.browser_pid}").exists():
                os.kill(self.browser_pid, signal.SIGTERM)
            self.relay.terminate()
            self.relay.wait(timeout=15)

    def open(self, url):
        return self.execute(f"await state.page.goto({json.dumps(url)})")

    def snapshot(self):
        return self.execute("console.log(await snapshot({page: state.page}))")

    def locator(self, role, name):
        return f"state.page.getByRole({json.dumps(role)}, {json.dumps(dict(name=name, exact=True))})"

    def click(self, role, name):
        return self.execute(f"await {self.locator(role, name)}.click()")

    def fill(self, role, name, text):
        return self.execute(f"const field = {self.locator(role, name)}; await field.click(); await field.fill({json.dumps(text)})")

    def select(self, name, option):
        return self.execute(f"await {self.locator('combobox', name)}.selectOption({json.dumps(dict(label=option))})")

    def check(self, role, name):
        return self.execute(f"await {self.locator(role, name)}.check()")

    def wait_text(self, text):
        literal = json.dumps(re.escape(text).replace(r"\ ", " "))
        return self.execute(f"await state.page.getByText(new RegExp({literal})).first().waitFor()")

    def wait_loaded(self):
        return self.execute("await state.page.waitForLoadState('load')")

    def screenshot(self, path):
        return self.execute(f"await state.page.screenshot({{path: {json.dumps(path)}, scale: 'css'}})")

    def readers(self):
        return ["snapshot", "snapshot_full", "clean_html", "markdown", "text", "html", "aria", "inspect"]

    def snapshot_full(self):
        return self.execute("console.log(await snapshot({page: state.page, showDiffSinceLastCall: false}))")

    def clean_html(self):
        return self.execute("console.log(await getCleanHTML({locator: state.page, showDiffSinceLastCall: false}))")

    def markdown(self):
        return self.execute("console.log(await getPageMarkdown({page: state.page, showDiffSinceLastCall: false}))")

    def text(self):
        return self.execute("console.log(await state.page.locator('body').innerText())")

    def html(self):
        return self.execute("console.log(await state.page.content())")

    def aria(self):
        return self.execute("console.log(await state.page.locator('body').ariaSnapshot())")

    def inspect(self):
        return self.execute("console.log(await inspect({locator: state.page.locator('body')}))")

    def set_header(self, base, name, value):
        with tempfile.NamedTemporaryFile("w", dir=".", suffix=".js") as script:
            script.write(f"""await state.page.route({json.dumps(base + '/**')}, route =>
                route.continue({{headers: {{...route.request().headers(), {json.dumps(name)}: {json.dumps(value)}}}}}))""")
            script.flush()
            self.run("-s", self.session, "-f", script.name)
        return True


if __name__ == "__main__":
    common.main(Playwriter)
