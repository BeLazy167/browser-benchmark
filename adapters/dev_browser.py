#!/usr/bin/env python3
"""dev-browser 1.0.0. Send a Puppeteer script per action to the same named page."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import common

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "tools/dev_browser/node_modules/dev-browser/bin/dev-browser-bin"


def selector(role, name):
    """Quote the Puppeteer ARIA selector as a JavaScript string."""
    return json.dumps(f"aria/[name={json.dumps(name)}][role={json.dumps(role)}]")


class DevBrowser:
    def __init__(self, variant):
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", type=Path, default=ROOT / "out" / f"dev_browser-{variant}")
        self.work = parser.parse_known_args()[0].out.resolve() / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        # A relative socket path also works under long checkout paths.
        self.env = dict(os.environ, HOME=str(self.work), DEV_BROWSER_HOME=str(self.work),
                        DEV_BROWSER_SOCKET="./daemon.sock", DEV_BROWSER_CHROME=common.chrome())
        self.setup = ""

    def run(self, *args, script=None):
        # A pipe can lose the tail of large --no-cap replies when the binary exits.
        with tempfile.TemporaryFile("w+", dir=self.work) as output:
            result = subprocess.run([CLI, *args], input=script, cwd=self.work, env=self.env,
                                    stdout=output, stderr=subprocess.PIPE, text=True, timeout=60)
            output.seek(0)
            reply = output.read()
        if result.returncode:
            raise RuntimeError((result.stderr or reply).strip())
        return reply + result.stderr

    def script(self, code, *flags):
        return self.run("--headless", *flags, script='const page = await browser.getPage("main");\n' + self.setup + code)

    def start(self):
        self.script("page.url()")

    def stop(self):
        self.run("stop")

    def open(self, url):
        return self.script(f'void await page.goto({json.dumps(url)}, {{waitUntil: "load"}})')

    def snapshot(self):
        return self.script("await page.snapshot()")

    def click(self, role, name):
        return self.script(f"await page.click({selector(role, name)})")

    def fill(self, role, name, text):
        return self.script(f"await page.fill({selector(role, name)}, {json.dumps(text)})")

    def select(self, name, option):
        # Puppeteer select() takes a value. Resolve it from the visible option label.
        return self.script(f"""
            const field = {selector("combobox", name)};
            const value = await page.$eval(field, (el, label) =>
                Array.from(el.options).find(o => o.label === label).value, {json.dumps(option)});
            await page.select(field, value)
        """)

    def check(self, role, name):
        return self.click(role, name)

    def wait_text(self, text):
        return self.script(f"void await page.waitForFunction(t => document.body.innerText.includes(t), {{}}, {json.dumps(text)})")

    def wait_loaded(self):
        return self.script("await page.waitForLoad()")

    def screenshot(self, path):
        reply = self.script('void await page.shot({name: "shot.png"})')
        os.replace(self.work / "tmp/shot.png", path)
        return reply

    def readers(self):
        return ["snapshot", "snapshot_interactive", "snapshot_no_urls", "snapshot_depth_4",
                "snapshot_boxes", "snapshot_main_frame", "snapshot_incremental", "snapshot_full", "text"]

    def snapshot_interactive(self):
        return self.script("await page.snapshot({interactive: true})")

    def snapshot_no_urls(self):
        return self.script("await page.snapshot({urls: false})")

    def snapshot_depth_4(self):
        return self.script("await page.snapshot({depth: 4})")

    def snapshot_boxes(self):
        return self.script("await page.snapshot({boxes: true})")

    def snapshot_main_frame(self):
        return self.script("await page.snapshot({frames: false})")

    def snapshot_incremental(self):
        # A new track reports the entire initial view.
        return self.script('(await page.snapshot({track: "main"})).incremental')

    def snapshot_full(self):
        return self.script("await page.snapshot({maxChars: Number.MAX_SAFE_INTEGER})", "--no-cap")

    def text(self):
        return self.script("await page.evaluate(() => document.body.innerText)")

    def set_header(self, base, name, value):
        # dev-browser removes request interception when each script ends.
        self.setup = f"""
            const origin = new URL({json.dumps(base)}).origin;
            await page.setRequestInterception(true);
            page.on("request", request => request.continue(
                new URL(request.url()).origin === origin
                    ? {{headers: {{...request.headers(), ...{json.dumps({name: value})}}}}}
                    : {{}}
            ));
        """
        return True


    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "dev-browser", "argv": [str(CLI)], "env": common.changed(self.env), "cwd": str(self.work), "note": "Pass --headless on every call that runs a script."}

if __name__ == "__main__":
    common.main(DevBrowser, daemon=False)
