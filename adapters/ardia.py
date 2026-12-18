#!/usr/bin/env python3
"""Ardia: a desktop browser with the user's own profile, driven by `ardia browse` (agent-browser's commands).

Ardia is not headless. It must already be running in a desktop session, and it delivers clicks only to a tab its
window shows, so every page opens with --show. Close the session's tabs with `stop`.
"""
import subprocess

import common
from agent_browser import AgentBrowser


class Ardia(AgentBrowser):
    def __init__(self, variant):
        self.engine = "ardia"
        self.base = ["ardia", "browse", "--session", "bb-ardia"]

    def start(self):
        self.run("open", "about:blank", "--show")

    def open(self, url):
        return self.run("open", url, "--show")

    def select(self, name, option):
        return self.run("select", f"[name={name.lower()}]", option)  # Ardia's select matches the visible label itself

    def guide(self):
        return subprocess.run(["ardia", "skills", "get"], capture_output=True, text=True).stdout

    def set_header(self, base, name, value):
        import json
        self.run("open", base + "/", "--show")
        self.run("set", "headers", json.dumps({name: value}))
        return True


if __name__ == "__main__":
    common.main(Ardia, daemon=False)
