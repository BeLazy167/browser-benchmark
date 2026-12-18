#!/usr/bin/env python3
"""browser-control CLI. inspect includes page text as well as the clickable refs."""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

import common

BIN = Path(__file__).resolve().parents[1] / "tools/browser_control/browser-control"


def descendants(node):
    yield node
    for child in node.get("children", []):
        yield from descendants(child)


def label_text(node):
    return " ".join(n["nodeValue"].strip() for n in descendants(node) if n["nodeName"] == "#text").strip()


def attributes(node):
    pairs = iter(node.get("attributes", []))
    return dict(zip(pairs, pairs))


class BrowserControl:
    def __init__(self, variant):
        # The CLI owns its daemon, so common.main does not change directory.
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--out", default="out")
        self.work = Path(parser.parse_known_args()[0].out).resolve() / "work"
        self.work.mkdir(exist_ok=True)
        self.env = dict(os.environ, HOME=str(self.work), TMPDIR="/proc/self/cwd",
                        XDG_CACHE_HOME=str(self.work), XDG_CONFIG_HOME=str(self.work),
                        BROWSER_CONTROL_CHROME=common.chrome(), BROWSER_CONTROL_CDP_URL="http://127.0.0.1:8952")
        self.refs_only = variant == "refs"
        self.last = ""
        self.fields = {}

    def run(self, *args):
        result = subprocess.run([BIN, *args], env=self.env, cwd=self.work, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    def start(self):
        self.run("init")
        self.run("launch", "--headless", "--port", "8952", "about:blank")
        deadline = time.monotonic() + 10
        while True:
            try:
                return self.run("status")
            except RuntimeError:
                if time.monotonic() >= deadline:
                    self.stop()
                    raise
                time.sleep(.1)

    def stop(self):
        return self.run("stop")

    def open(self, url):
        self.last = ""
        return self.run("open", url) + self.wait_loaded()

    def snapshot(self):
        self.last = self.snapshot_refs() if self.refs_only else self.inspect()
        self.fields.clear()
        return self.last

    def click(self, role, name):
        pattern = rf'^(@e\d+) {re.escape(role)} "{re.escape(name)}"'
        extra = ""
        if not re.search(pattern, self.last, re.M):
            extra = self.snapshot()
        match = re.search(pattern, self.last, re.M)
        if not match:
            raise RuntimeError(f'no {role} named "{name}" in {self.last}')
        self.last = ""
        self.fields.clear()
        result = extra + self.run("click", match[1])
        return result + self.wait_loaded() if role == "link" else result

    def field(self, role, name):
        # inspect reports every input as "textbox", even checkboxes. Match its
        # refs to their enclosing labels and option values with the CLI's CDP command.
        extra = ""
        if not self.fields:
            if not self.last:
                extra = self.snapshot()
            tree = self.document()
            extra += tree
            for label in descendants(json.loads(tree)["root"]):
                if label["nodeName"] != "LABEL":
                    continue
                title = " ".join(label_text(n) for n in label.get("children", []) if n["nodeName"] == "#text").strip()
                for node in descendants(label):
                    attrs = attributes(node)
                    ref = attrs.get("data-browser-control-ref")
                    if not ref or not re.search(rf"^@{re.escape(ref)} ", self.last, re.M):
                        continue
                    kind = attrs.get("type")
                    if node["nodeName"] == "SELECT":
                        kind = "combobox"
                    elif kind not in ("checkbox", "radio"):
                        kind = "textbox"
                    options = {label_text(n): attributes(n).get("value", label_text(n))
                               for n in descendants(node) if n["nodeName"] == "OPTION"}
                    # Hidden elements retain old refs. Scope the ref to the field
                    # type so a hidden button cannot receive a textbox action.
                    target = f'{node["localName"]}[data-browser-control-ref="{ref}"]'
                    self.fields[kind, title] = (target, options)
        ref, options = self.fields[role, name]
        return extra, ref, options

    def fill(self, role, name, text):
        extra, ref, _ = self.field(role, name)
        return extra + self.run("fill", ref, text)

    def select(self, name, option):
        extra, ref, values = self.field("combobox", name)
        return extra + self.run("select", ref, values[option])

    def check(self, role, name):
        extra, ref, _ = self.field(role, name)
        return extra + self.run("click", ref)

    def wait_text(self, text):
        deadline = time.monotonic() + 10
        replies = []
        while True:
            page = self.text()
            replies.append(page)
            if text in page:
                return "".join(replies)
            if time.monotonic() >= deadline:
                raise TimeoutError(f'waiting for "{text}", browser-control text returned {page[:400]}')
            time.sleep(.1)

    def wait_loaded(self):
        return self.run("wait", "load")

    def screenshot(self, path):
        return self.run("screenshot", path)

    def readers(self):
        # observe is an alias of snapshot.
        other = "inspect" if self.refs_only else "snapshot_refs"
        return ["snapshot", other, "inspect_json", "snapshot_json", "text", "page_info", "document", "accessibility"]

    def document(self):
        return self.run("cdp", "DOM.getDocument", '{"depth":-1}')

    def accessibility(self):
        return self.run("cdp", "Accessibility.getFullAXTree")

    def inspect(self):
        return self.run("inspect")

    def inspect_json(self):
        return self.run("inspect", "--json")

    def snapshot_refs(self):
        return self.run("snapshot")

    def snapshot_json(self):
        return self.run("snapshot", "--json")

    def text(self):
        return self.run("text")

    def page_info(self):
        return self.run("page-info")

    def set_header(self, base, name, value):
        return False


if __name__ == "__main__":
    common.main(BrowserControl, daemon=False)
