#!/usr/bin/env python3
"""Browser Use CLI, variant ax. Pipe explicit Python commands to its local daemon."""
import argparse
import os
import shutil
import subprocess
from pathlib import Path

import common

CLI = Path(__file__).resolve().parents[1] / "tools/browser_use/venv/bin/browser-use"

# The CLI skill recommends filtering the accessibility tree in Python before printing.
# Read each document in tree order, including child frames, without duplicate inline boxes.
TREE = """
def walk(node, nodes):
    yield node
    for child in node.get('childIds', []):
        yield from walk(nodes[child], nodes)

def tree(frame):
    data = cdp('Accessibility.getFullAXTree', frameId=frame['frame']['id'])['nodes']
    nodes = {n['nodeId']: n for n in data}
    for n in walk(data[0], nodes):
        role = n['role']['value']
        name = n.get('name', {}).get('value', '')
        if not n['ignored'] and role != 'InlineTextBox' and name:
            print(n.get('backendDOMNodeId'), role, name)
    for child in frame.get('childFrames', []):
        tree(child)

tree(cdp('Page.getFrameTree')['frameTree'])
"""

TARGET = """
nodes = cdp('Accessibility.getFullAXTree')['nodes']
node = next(n for n in nodes if n['role']['value'] == role and n.get('name', {}).get('value') == name)
target = node['backendDOMNodeId']
"""
CLICK = """
q = cdp('DOM.getBoxModel', backendNodeId=target)['model']['content']
click_at_xy(sum(q[0::2])/4, sum(q[1::2])/4)
"""
LOAD = """
if not wait_for_load():
    raise TimeoutError('Page load timed out')
"""


class BrowserUse:
    def __init__(self, variant):
        if variant not in ("", "ax"):
            raise ValueError("Expected the ax variant")
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", default="out", type=Path)
        self.work = parser.parse_known_args()[0].out.resolve() / "work"
        self.work.mkdir(exist_ok=True)
        # AF_UNIX paths are limited to 107 bytes. Use the harness's short runtime directory.
        self.runtime = Path(common.sock_path("browser_use", variant)).with_suffix("")
        self.env = dict(HOME=str(self.work), PATH=os.environ["PATH"], BH_CHROME_PATH=common.chrome(),
                        BH_RUNTIME_DIR=str(self.runtime), BH_TAB_MARKER="0", BH_TELEMETRY="0",
                        BROWSER_USE_NO_UPDATE_CHECK="1", ANONYMIZED_TELEMETRY="false",
                        PYTHONDONTWRITEBYTECODE="1")

    def run(self, script, *args):
        result = subprocess.run([CLI, *args], input=script, cwd=self.work, env=self.env,
                                text=True, capture_output=True, timeout=60)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip())
        return result.stdout

    def start(self):
        try:
            return self.run("new_tab()")
        except Exception:
            self.stop()
            raise

    def stop(self):
        output = self.run("", "--reload")
        # Keep the daemon's remaining logs and lock files with this run.
        logs = self.work / "runtime"
        logs.mkdir(exist_ok=True)
        for item in self.runtime.glob("bu-default-chromium.*"):
            if item.is_file():
                shutil.move(item, logs / item.name)
        self.runtime.rmdir()
        return output

    def open(self, url):
        return self.run(f"goto_url({url!r})\n" + LOAD)

    def snapshot(self):
        return self.run(TREE)

    def target(self, role, name):
        return f"role, name = {role!r}, {name!r}\n" + TARGET

    def click(self, role, name):
        return self.run(self.target(role, name) + CLICK)

    def fill(self, role, name, text):
        return self.run(self.target(role, name) + CLICK +
                        f"press_key('a', modifiers=2)\npress_key('Backspace')\ntype_text({text!r})")

    def select(self, name, option):
        return self.run(self.target("combobox", name) + f"""
children = set(node.get('childIds', []))
options = []
for n in nodes:
    if n['nodeId'] in children:
        children.update(n.get('childIds', []))
        if n['role']['value'] == 'option':
            options.append(n['name']['value'])
cdp('DOM.focus', backendNodeId=target)
press_key('Home')
for _ in range(options.index({option!r})):
    press_key('ArrowDown')
""")

    check = click

    def wait_text(self, text):
        return self.run(f"""
import time
deadline = time.monotonic() + 10
while {text!r} not in js('document.body.innerText'):
    if time.monotonic() > deadline:
        raise TimeoutError('Text did not appear')
    wait(0.05)
""")

    def wait_loaded(self):
        return self.run(LOAD)

    def screenshot(self, path):
        return self.run(f"print(capture_screenshot({path!r}))")

    def readers(self):
        return ["snapshot", "raw_ax", "page_info", "text", "html"]

    def raw_ax(self):
        return self.run("print(cdp('Accessibility.getFullAXTree')['nodes'])")

    def page_info(self):
        return self.run("print(page_info())")

    def text(self):
        return self.run("print(js('document.body.innerText'))")

    def html(self):
        return self.run("print(js('document.documentElement.outerHTML'))")

    def guide(self):
        return self.run("", "skill", "show")

    def set_header(self, base, name, value):
        return False  # Network.setExtraHTTPHeaders applies to all origins.


    def shell(self):
        """How a model reaches the session `start` made; model_run.py turns this into a command on its PATH."""
        return {"name": "browser-use", "argv": [str(CLI)], "env": self.env, "bare_env": True, "cwd": str(self.work)}

if __name__ == "__main__":
    common.main(BrowserUse, daemon=False)
