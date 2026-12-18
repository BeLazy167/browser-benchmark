"""Shared Chrome and e2e CLI lifecycle for the benchmark."""
import errno
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "adapters"))
from common import chrome

KEYS = ("read_price", "navigate_release", "form_order", "wait_last_item", "dialog_code",
        "dialog_result", "screenshot_file", "embed_frame", "embed_shadow")


@contextmanager
def browser(out):
    """Give the web engine a CDP endpoint for the benchmark's own Chrome."""
    profile = tempfile.mkdtemp(dir=out)
    try:
        process = subprocess.Popen([chrome(), "--headless", "--no-first-run", "--no-default-browser-check",
                                    "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 20
            while not port_file.exists():
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Chrome failed to start (exit {process.poll()})")
                time.sleep(0.02)
            port, path = port_file.read_text().splitlines()
            yield f"ws://127.0.0.1:{port}{path}"
        finally:
            process.terminate()
            process.wait(timeout=10)
    finally:
        # Chrome helpers can finish a pending profile write just after Chrome exits.
        for attempt in range(5):
            try:
                shutil.rmtree(profile)
                break
            except OSError as error:
                if error.errno != errno.ENOTEMPTY or attempt == 4:
                    raise
                time.sleep(0.1)


def run(mode, base, out, endpoint, keys=None):
    """Use fresh runner output inside the project, then keep it with this run."""
    goals = mode in ("llm", "jev")
    name = "goals" if goals else mode
    if mode == "locators" or goals:
        (out / "answers.json").write_text(json.dumps(dict.fromkeys(KEYS)))
        for old in ("shot.png", "steps.json", "trees.jsonl"):
            (out / old).unlink(missing_ok=True)
    elif mode == "sizes":
        (out / "sizes.json").unlink(missing_ok=True)
    env = dict(os.environ, E2E_TELEMETRY_DISABLED="1", BENCH_E2E_MODE=mode,
               BENCH_E2E_BASE=base.rstrip("/"), BENCH_E2E_OUT=str(out), BENCH_E2E_CDP=endpoint)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        cmd = ["npx", "--no-install", "e2e", "run", f"tests/{name}.e2e.ts", "--output", tmp]
        if goals:
            cmd.append("--ai-trace")
        result = subprocess.run(cmd, env=env | (keys or {}), cwd=ROOT, capture_output=True, text=True)
        log = result.stdout + result.stderr
        for value in (keys or {}).values():
            if value:
                log = log.replace(value, "[redacted]")
        (Path(tmp) / "runner.log").write_text(log)
        dest = out / f"e2e-{mode}-{Path(tmp).name}"
        if not (Path(tmp) / "report.json").exists():
            raise RuntimeError(log[-2000:])
        shutil.move(tmp, dest)
        return dest / "report.json"
