"""The one flow every tool runs, and the record of what the tool printed.

A driver gives the flow these actions: open, snapshot, click, fill, select, check, wait_text, wait_loaded and screenshot.
Each action returns the text the tool printed, which is what an agent would have to read. The flow reads its
answers only from snapshot text, so a tool that cannot show a value in its snapshot cannot answer.
"""
import argparse
import glob
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

def chrome():
    """The one Chrome binary every Chrome-based tool is pointed at, so the browser is not what differs."""
    return os.environ.get("BENCH_CHROME_BIN") or sorted(glob.glob(os.path.expanduser("~/.agent-browser/browsers/chrome-*/chrome")))[-1]


ORDER = {"name": "Ada Lovelace", "email": "ada@example.com", "size": "Medium", "shipping": "Express"}


class Recorder:
    """Wraps a driver: counts the bytes and time of every action."""

    def __init__(self, driver, out):
        self.driver, self.out, self.steps, self.task = driver, Path(out), [], ""

    def __getattr__(self, name):
        action = getattr(self.driver, name)

        def call(*args, **kwargs):
            started = time.perf_counter()
            text = action(*args, **kwargs) or ""
            self.steps.append({"task": self.task, "action": name, "bytes": len(text.encode()), "ms": round((time.perf_counter() - started) * 1000, 1)})
            return text
        return call


def changed(env):
    """The variables an adapter sets or changes. `shell()` returns these, never the whole environment, which can hold keys."""
    return {name: value for name, value in env.items() if os.environ.get(name) != value}


def near(text, label, pattern, window=400):
    """The first match of pattern within `window` characters after label, or None."""
    at = text.find(label)
    if at < 0:
        return None
    found = re.search(pattern, text[at + len(label): at + len(label) + window])
    return found.group(1) if found else None


def task_read(d, base, out, answers):
    d.open(base + "/")
    answers["read_price"] = near(d.snapshot(), "Bracket", r"(\$\d+\.\d\d)")


def task_navigate(d, base, out, answers):
    d.open(base + "/")
    d.snapshot()
    d.click("link", "Docs")
    d.wait_text("Guides for the parts catalog")
    d.wait_loaded()  # the click loads a new page; its script must run before the next click
    d.click("link", "Changelog")
    d.wait_text("Latest release")
    answers["navigate_release"] = near(d.snapshot(), "Latest release", r"(v\d+\.\d+\.\d+)")


def task_form(d, base, out, answers):
    d.open(base + "/order")
    d.snapshot()
    d.fill("textbox", "Full name", ORDER["name"])
    d.fill("textbox", "Email", ORDER["email"])
    d.select("Size", ORDER["size"])
    d.check("checkbox", "Gift wrap")
    d.check("radio", ORDER["shipping"])
    d.click("button", "Place order")
    d.wait_text("confirmed")
    order = re.search(r"Order (#\d+) confirmed", d.snapshot())
    answers["form_order"] = order.group(1) if order else None


def task_wait(d, base, out, answers):
    d.open(base + "/inventory")
    d.snapshot()
    d.click("button", "Load more")
    d.wait_text("Loaded 5 more")
    items = re.findall(r"Item [A-Z]{6}", d.snapshot())
    answers["wait_last_item"] = items[-1] if items else None


def task_dialog(d, base, out, answers):
    d.open(base + "/account")
    d.snapshot()
    d.click("button", "Show recovery code")
    d.wait_text("Your recovery code is")
    code = near(d.snapshot(), "recovery code is", r"\b([A-Z]{6})\b")
    answers["dialog_code"] = code
    d.click("button", "Close")
    d.fill("textbox", "Confirmation code", code or "")
    d.click("button", "Confirm")
    d.wait_text("Code ")
    answers["dialog_result"] = "accepted" if "Code accepted" in d.snapshot() else "not accepted"


def task_screenshot(d, base, out, answers):
    d.open(base + "/visual")
    shot = Path(out) / "shot.png"
    d.screenshot(str(shot))
    answers["screenshot_file"] = str(shot) if shot.exists() else None


def task_embed(d, base, out, answers):
    d.open(base + "/embed")
    text = d.snapshot()
    answers["embed_frame"] = near(text, "Frame token", r"\b([A-Z]{8})\b")
    answers["embed_shadow"] = near(text, "Shadow token", r"\b([A-Z]{8})\b")


TASKS = {"read": task_read, "navigate": task_navigate, "form": task_form, "wait": task_wait, "dialog": task_dialog,
         "screenshot": task_screenshot, "embed": task_embed}


def flow(driver, base, out):
    """Seven tasks on the test site. A task the tool cannot do is recorded with the tool's error, and the next one runs."""
    d = Recorder(driver, out)
    answers, errors = {}, {}
    Path(out).mkdir(parents=True, exist_ok=True)
    for old in ("answers.json", "steps.json", "shot.png"):
        (Path(out) / old).unlink(missing_ok=True)
    for name, task in TASKS.items():
        d.task = name
        try:
            task(d, base, out, answers)
        except Exception as error:
            errors[name] = f"{type(error).__name__}: {error}"[:600]
    answers["errors"] = errors
    (Path(out) / "answers.json").write_text(json.dumps(answers, indent=1))
    (Path(out) / "steps.json").write_text(json.dumps(d.steps))
    return answers


def sock_path(tool, variant):
    folder = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "browser-benchmark"
    folder.mkdir(mode=0o700, exist_ok=True)
    return str(folder / f"{tool}-{variant or 'default'}.sock")


def serve(driver, path):
    """Hold one live driver (its browser, its MCP server) and run the actions a flow sends, one JSON line each."""
    driver.start()
    if os.path.exists(path):
        os.unlink(path)
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(path)
    listener.listen(4)
    while True:
        conn, _ = listener.accept()
        with conn, conn.makefile("rw") as stream:
            for line in stream:
                request = json.loads(line)
                if request["action"] == "__stop__":
                    try:
                        driver.stop()
                    finally:
                        os.unlink(path)
                        stream.write('{"ok": ""}\n')
                        stream.flush()
                    return
                try:
                    reply = {"ok": getattr(driver, request["action"])(*request["args"])}
                except Exception as error:
                    reply = {"error": f"{type(error).__name__}: {error}"[:2000]}
                stream.write(json.dumps(reply) + "\n")
                stream.flush()


class Remote:
    """What a flow uses in place of the driver when the driver lives in the daemon."""

    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(120)
        self.sock.connect(path)
        self.stream = self.sock.makefile("rw")

    def __getattr__(self, name):
        def call(*args):
            self.stream.write(json.dumps({"action": name, "args": args}) + "\n")
            self.stream.flush()
            reply = json.loads(self.stream.readline())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            return reply["ok"]
        return call


def main(make_driver, daemon=True):
    """Every adapter's command line: start | flow | stop | sizes | leak | shell, then the variant.

    With daemon=True, `start` leaves a process running that holds the driver, as an agent's session would, and the
    other verbs talk to it. A tool that keeps its own background process between commands passes daemon=False.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("verb", choices=["start", "flow", "stop", "sizes", "leak", "shell", "__serve__"])
    ap.add_argument("variant", nargs="?", default="")
    ap.add_argument("--base", default="http://127.0.0.1:8931")
    ap.add_argument("--out", default="out")
    ap.add_argument("--secret", default="")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tool = Path(sys.argv[0]).stem
    path = sock_path(tool, args.variant)
    if args.verb == "shell":  # for model_run.py: how a model reaches this tool's session
        return print(json.dumps(make_driver(args.variant).shell()))
    if args.verb == "__serve__":
        work = out / "work"
        work.mkdir(exist_ok=True)
        os.chdir(work)  # tools that drop files next to themselves drop them here
        return serve(make_driver(args.variant), path)
    if not daemon:
        driver = make_driver(args.variant)
    elif args.verb == "start":
        log = open(out / "daemon.log", "w")
        subprocess.Popen([sys.executable, sys.argv[0], "__serve__", args.variant, "--out", str(out)], stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.time() + 90
        while not os.path.exists(path):
            if time.time() > deadline:
                sys.exit(f"start failed: no daemon after 90 s; see {out / 'daemon.log'}")
            time.sleep(0.05)
        return
    else:
        driver = Remote(path)
    if args.verb == "start":
        driver.start()
    elif args.verb == "stop":
        if daemon:
            driver.__getattr__("__stop__")()
        else:
            driver.stop()
    elif args.verb == "flow":
        for name, error in flow(driver, args.base, out)["errors"].items():
            print(f"{name}: {error}"[:300], file=sys.stderr)
    elif args.verb == "sizes":
        # How much an agent must read for one page of 300 rows, per way of reading the tool offers.
        driver.open(args.base + "/big")
        texts = {name: getattr(driver, name)() or "" for name in driver.readers()}
        sizes = {name: len(text.encode()) for name, text in texts.items()}
        try:
            sizes["guide"] = len((driver.guide() or "").encode())  # optional: what an agent loads before acting
        except (AttributeError, RuntimeError):
            pass
        # A read is complete when it shows the first, the middle and the last of the 300 rows.
        complete = {name: all(row in text for row in ("Part 001", "Part 150", "Part 300")) for name, text in texts.items()}
        (out / "sizes.json").write_text(json.dumps({"bytes": sizes, "complete": complete}))
        print(json.dumps(sizes))
    elif args.verb == "leak":
        # Does a header meant for the test site also go to another origin the page contacts?
        supported = bool(driver.set_header(args.base, "X-Bench-Secret", args.secret))
        if supported:
            driver.open(args.base + "/leak")
            driver.wait_text("done")
        print(json.dumps({"supported": supported}))
