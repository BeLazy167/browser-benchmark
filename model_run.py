#!/usr/bin/env python3
"""Model-driven runs: one coding model does the seven tasks with a tool, and check.py scores the run.

    python3 model_run.py agent-browser-chrome mcp-playwright --runs 3
    python3 model_run.py e2e-agent-sonnet e2e-agent-jev      # e2e's own agents; see e2e/run_goals.py for the keys

For each run: new site values, the tool's session started by its adapter, then one headless Claude Code session
with no user settings, no skills and no tools except the ones named here. The model gets model/TASKS.md and
nothing about how the tool works.

  - A command-line tool is one command on the model's PATH, wired to the running session (the adapter's `shell`).
  - An MCP server is attached as an MCP server, and the model has no shell.
  - A library is a `python` that has it installed.

Writes results-model/<id>.json and keeps every transcript under out-model/<id>/run-<n>/.
Needs the `claude` command, signed in.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import check
from bench import ROOT, free_port, http

SYSTEM = "You operate a web browser for a user with the tools you are given. Work without asking questions."
WRAPPER = """#!/usr/bin/env python3
import json, os, sys
s = json.load(open({spec!r}))
if s.get("cwd"):
    os.chdir(s["cwd"])
env = s.get("env") or dict()
os.execve(s["argv"][0], s["argv"] + sys.argv[1:] + s.get("tail", []), env if s.get("bare_env") else dict(os.environ) | env)
"""
E2E = {"e2e-agent-sonnet": ("llm", "e2e, its own agent", os.environ.get("BENCH_E2E_MODEL", "anthropic/claude-sonnet-5.5") + " through Vercel AI Gateway"),
       "e2e-agent-jev": ("jev", "e2e, its decision executor", "jev-latest, with " + os.environ.get("BENCH_E2E_TEXT_MODEL", "openai/gpt-6-luna") + " for text")}
OTHER_HTTP = re.compile(r"\b(curl|wget|urllib|requests\.|httpx|http\.client|fetch\()")


def prepare(spec, out):
    """Give the model its way to the tool. Returns (the words for the tool, setup sentences, extra claude arguments)."""
    if "mcp" in spec:
        config = out / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"browser": {"command": spec["mcp"][0], "args": spec["mcp"][1:]}}}))
        return "the browser tools you have", "", ["--mcp-config", str(config), "--tools", "Write", "--allowedTools", "Write", "mcp__browser"]
    name = spec["name"]
    spec["argv"][0] = shutil.which(spec["argv"][0]) or spec["argv"][0]
    (out / "shell.json").write_text(json.dumps(spec))
    (out / "bin").mkdir(exist_ok=True)
    wrapper = out / "bin" / name
    wrapper.write_text(WRAPPER.format(spec=str(out / "shell.json")))
    wrapper.chmod(0o755)
    if "library" in spec:
        words, setup = f"Python scripts that use {spec['library']}", f"Run a script with the `{name}` command, which has the library installed."
    else:
        words, setup = f"the `{name}` command", f"A browser session is already running. `{name} --help` shows the commands."
        if spec.get("cwd"):
            setup += f" The command runs in the folder {spec['cwd']}, so a relative path resolves there."
    return words, (setup + " " + spec.get("note", "")).strip(), ["--tools", "Bash,Write,Read", "--allowedTools", "Bash", "Write", "Read"]


def ask_model(prompt, extra, out, model, limit):
    """One headless session. Returns what it cost, counted from its event stream."""
    command = ["claude", "-p", prompt, "--model", model, "--system-prompt", SYSTEM, "--setting-sources", "", "--strict-mcp-config",
               "--disable-slash-commands", "--no-session-persistence", "--output-format", "stream-json", "--verbose", *extra]
    env = os.environ | {"PATH": f"{out / 'bin'}:{os.environ['PATH']}"}
    began = time.perf_counter()
    with open(out / "transcript.jsonl", "w") as transcript:
        session = subprocess.Popen(command, cwd=out, env=env, stdout=transcript, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, start_new_session=True)
        try:
            _, stderr = session.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(session.pid, signal.SIGTERM)
            _, stderr = session.communicate()
            stderr = f"stopped after {limit} s\n{stderr}"
    cost = {"seconds": round(time.perf_counter() - began, 1), "tool_calls": 0, "tool_output_bytes": 0, "other_http": False}
    for line in (out / "transcript.jsonl").read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        blocks = event.get("message", {}).get("content", []) if event.get("type") in ("assistant", "user") else []
        for block in blocks if isinstance(blocks, list) else []:
            if block.get("type") == "tool_use":
                cost["tool_calls"] += 1
                cost["other_http"] |= bool(OTHER_HTTP.search(json.dumps(block.get("input", {}))))  # shell commands and written files
            elif block.get("type") == "tool_result":
                content = block.get("content")
                cost["tool_output_bytes"] += len((content if isinstance(content, str) else json.dumps(content)).encode())
        if event.get("type") == "result":
            used = list(event.get("modelUsage", {}).values())
            cost |= {"turns": event.get("num_turns"), "cost_usd": round(event.get("total_cost_usd") or 0, 4),
                     "input_tokens": sum(u["inputTokens"] + u["cacheReadInputTokens"] + u["cacheCreationInputTokens"] for u in used),
                     "cached_input_tokens": sum(u["cacheReadInputTokens"] for u in used),
                     "output_tokens": sum(u["outputTokens"] for u in used), "final": (event.get("result") or "")[:500]}
            if event.get("is_error"):
                cost["error"] = str(event.get("subtype"))
    if "turns" not in cost:
        cost["error"] = (stderr or "no result event").strip()[-400:]
    return cost


def score(run, n, base, out, expected):
    """check.py's verdict on the run, from the site's record and the answers file."""
    log = http(base + "/__run/log")
    try:
        answers = json.loads((out / "answers.json").read_text())
    except (OSError, ValueError):
        answers = {}
    verdict = check.check(expected, log, answers)
    run["tasks"] = {task: bool(verdict[task]) for task in check.TASKS}
    run["passed"] = sum(run["tasks"].values())
    (out / "expected.json").write_text(json.dumps(expected))
    (out / "log.json").write_text(json.dumps(log))
    print(f"   run {n}: {''.join(str(int(v)) for v in run['tasks'].values())}  {run.get('seconds')} s  {run.get('turns')} model calls  {run.get('tool_calls')} tool calls  "
          f"{run.get('input_tokens')} in  {run.get('output_tokens')} out  ${run.get('cost_usd')}  {run.get('error', '')}", flush=True)
    return run


def run_e2e(tid, base, args):
    """e2e is its own harness: its agent, or its decision executor, does the same goals from a test file."""
    mode, label, model = E2E[tid]
    versions = json.loads((ROOT / "e2e" / "package.json").read_text())["dependencies"]
    runs = []
    for n in range(1, args.runs + 1):
        out = ROOT / "out-model" / tid / f"run-{n}"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        expected = http(base + "/__run/new", post=True)
        done = subprocess.run([sys.executable, str(ROOT / "e2e" / "run_goals.py"), mode, "--base", base, "--out", str(out)], capture_output=True, text=True, timeout=args.limit)
        try:
            told = json.loads(done.stdout.strip().splitlines()[-1])
            run = {"seconds": round(told["seconds"], 1), "turns": told["model_calls"], "input_tokens": told["input_tokens"], "output_tokens": told["output_tokens"],
                   "cost_usd": told["cost_usd"] and round(told["cost_usd"], 4), "tasks_reported": told["tasks_reported"]}
            run |= {k: told[k] for k in ("decision_model_calls", "text_model_calls") if k in told}
        except (ValueError, IndexError, KeyError):
            run = {"error": (done.stderr or done.stdout).strip()[-400:]}
        runs.append(score(run, n, base, out, expected))
    return {"id": tid, "label": label, "version": versions["e2e"], "model": model, "runs": runs}


def run_tool(tool, base, args):
    env = os.environ | {k: str(ROOT / v) if v.startswith("tools/") else v for k, v in tool.get("env", {}).items()}
    runs = []
    for n in range(1, args.runs + 1):
        out = ROOT / "out-model" / tool["id"] / f"run-{n}"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        adapter = lambda verb: subprocess.run([sys.executable, str(ROOT / "adapters" / tool["adapter"]), verb, tool["variant"], "--base", base, "--out", str(out)],
                                              env=env, cwd=out, capture_output=True, text=True, timeout=300)
        told = adapter("shell")
        if told.returncode:
            sys.exit(f"{tool['adapter']} cannot say how a model reaches it (see adapters/README.md, shell()): {told.stderr.strip()[-300:]}")
        spec = json.loads(told.stdout)
        session = spec.get("session", "mcp" not in spec)
        if session:
            adapter("stop")  # a session left from an earlier run
            started = adapter("start")
            if started.returncode:
                runs.append({"error": "start failed: " + (started.stderr or started.stdout).strip()[-300:]})
                continue
        words, setup, extra = prepare(spec, out)
        expected = http(base + "/__run/new", post=True)
        prompt = (ROOT / "model" / "TASKS.md").read_text().replace("{base}", base).replace("{out}", str(out)).replace("{tool}", words)
        try:
            run = ask_model(prompt + ("\nSetup: " + setup + "\n" if setup else ""), extra, out, args.model, args.limit)
        finally:
            if session:
                adapter("stop")
        runs.append(score(run, n, base, out, expected))
    return {"id": tool["id"], "label": tool["label"], "version": tool.get("version", ""), "model": args.model, "runs": runs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--limit", type=int, default=900, help="seconds before a session is stopped")
    args = ap.parse_args()
    tools = [t for t in json.loads((ROOT / "tools.json").read_text()) if t["id"] in args.ids] + [{"id": tid} for tid in E2E if tid in args.ids]
    port = free_port()
    server = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--port", str(port)], stdout=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            http(base + "/__run/new", post=True)
            break
        except OSError:
            time.sleep(0.1)
    try:
        (ROOT / "results-model").mkdir(exist_ok=True)
        harness = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip() if any(t["id"] not in E2E for t in tools) else ""
        for tool in tools:
            print(f"== {tool['id']}", flush=True)
            result = run_e2e(tool["id"], base, args) | {"harness": "e2e"} if tool["id"] in E2E else run_tool(tool, base, args) | {"harness": harness}
            (ROOT / "results-model" / f"{tool['id']}.json").write_text(json.dumps(result, indent=1))
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
