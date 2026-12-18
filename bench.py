#!/usr/bin/env python3
"""Run the benchmark for the tools named in tools.json and write results/<id>.json.

    python3 bench.py                      # every tool
    python3 bench.py agent-browser-chrome mcp-playwright
    python3 bench.py --checked 20 --timed 10

For each tool, in this order:
  1. start it inside its own systemd scope, so every process it leaves running can be found;
  2. checked runs: a fresh set of site values, the flow, then check.py against the site's request record;
  3. memory: the sum of Pss over every process in the scope, with the last page still open;
  4. warm time: hyperfine on the flow alone, with the tool's session already running;
  5. page sizes: bytes of each way the tool can read one 300-row page, and whether that read shows the last row;
  6. header probe: does a header meant for the site reach another origin;
  7. stop it, then cold time: hyperfine on start + flow + stop.

Needs Linux with systemd user sessions and cgroup v2, hyperfine, and Python 3.11 or newer.
"""
import argparse
import json
import os
import platform
import shutil
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import check

ROOT = Path(__file__).resolve().parent
HYPERFINE = os.environ.get("BENCH_HYPERFINE", "hyperfine").split()
SLICE = "bbench.slice"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http(url, post=False):
    with urllib.request.urlopen(urllib.request.Request(url, data=b"" if post else None, method="POST" if post else "GET"), timeout=30) as r:
        return json.loads(r.read())


def scope_pids(unit):
    group = subprocess.run(["systemctl", "--user", "show", "-p", "ControlGroup", "--value", unit], capture_output=True, text=True).stdout.strip()
    if not group:
        return []
    pids = []
    for procs in Path("/sys/fs/cgroup" + group).rglob("cgroup.procs"):
        pids += [int(p) for p in procs.read_text().split()]
    return pids


def pss_mib(pids):
    total = 0
    for pid in pids:
        try:
            total += next(int(line.split()[1]) for line in open(f"/proc/{pid}/smaps_rollup") if line.startswith("Pss:"))
        except (OSError, StopIteration):
            pass
    return round(total / 1024, 1)


def hyperfine(command, runs, warmup, out, env):
    done = subprocess.run([*HYPERFINE, "--runs", str(runs), "--warmup", str(warmup), "--export-json", str(out), "--shell=default", command], capture_output=True, text=True, env=env)
    if done.returncode != 0:
        return {"error": (done.stderr or done.stdout).strip()[-400:]}
    result = json.loads(Path(out).read_text())["results"][0]
    wall = result.get("summary", {}).get("time_wall_clock") or result  # hyperfine 2 nests the summary; 1.x is flat
    return {k: round(wall[k], 4) if wall.get(k) is not None else None for k in ("mean", "stddev", "median", "min", "max")} | {"runs": runs}


def header_probe(cmd, env, base):
    """Set a header for the site, load a page that contacts a second origin, and read where the header went."""
    expected = http(base + "/__run/new", post=True)
    leak = subprocess.run(cmd("leak", "--secret", expected["secret"]), env=env, capture_output=True, text=True, timeout=300)
    try:
        supported = json.loads(leak.stdout.strip().splitlines()[-1])["supported"]
    except (ValueError, IndexError, KeyError):
        return {"header": "probe failed", "header_error": (leak.stderr or leak.stdout).strip()[-300:]}
    if not supported:
        return {"header": "no such feature"}
    log = http(base + "/__run/log")
    on_site = any(e["secret"] == expected["secret"] and e["host"].startswith("127.0.0.1") for e in log)
    other = [e for e in log if e["host"].startswith("localhost")]
    if not on_site:
        return {"header": "not sent"}
    if any(e["secret"] == expected["secret"] for e in other):
        return {"header": "leaks to another origin"}
    # Without a request at the second origin there is nothing to show the header stayed away from it.
    return {"header": "stays on the site" if other else "sent to the site; the second origin got no request"}


def run_tool(tool, base, args):
    tid = tool["id"]
    out = ROOT / "out" / tid
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ | {k: str(ROOT / v) if v.startswith("tools/") else v for k, v in tool.get("env", {}).items()}
    adapter = [sys.executable, str(ROOT / "adapters" / tool["adapter"])]
    tail = [tool["variant"], "--base", base, "--out", str(out)]
    cmd = lambda verb, *more: [*adapter, verb, *tail, *more]
    shell = lambda verb: " ".join(f"'{part}'" for part in cmd(verb))
    unit = f"bbench-{tid}-{os.getpid()}.scope"
    result = {"id": tid, "label": tool["label"], "group": tool["group"], "version": tool.get("version", ""), "load_average_at_start": os.getloadavg()[0]}

    subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)  # a session left from an earlier run
    started = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--slice", SLICE, "--unit", unit, "--", *cmd("start")], env=env, capture_output=True, text=True, timeout=300)
    if started.returncode != 0:
        result["start_error"] = (started.stderr or started.stdout).strip()[-600:]
        return result

    if args.header_only:
        result = json.loads((ROOT / "results" / f"{tid}.json").read_text()) | header_probe(cmd, env, base)
        subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
        return result
    if args.sizes_only:
        result = json.loads((ROOT / "results" / f"{tid}.json").read_text())
        sizes = subprocess.run(cmd("sizes"), env=env, capture_output=True, text=True, timeout=300)
        try:
            result["page_bytes"] = json.loads(sizes.stdout.strip().splitlines()[-1])
            result["page_complete"] = json.loads((out / "sizes.json").read_text())["complete"]
        except (ValueError, IndexError, KeyError, OSError):
            result["page_bytes_error"] = (sizes.stderr or sizes.stdout).strip()[-300:]
        subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
        return result
    if args.timing_only:
        previous = json.loads((ROOT / "results" / f"{tid}.json").read_text())
        result = previous | {"load_average_at_start": os.getloadavg()[0]}
        result["warm"] = hyperfine(shell("flow"), args.timed, 2, out / "warm.json", env)
        subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
        time.sleep(1)
        if scope_pids(unit):
            subprocess.run(["systemctl", "--user", "kill", unit], capture_output=True)
        result["cold"] = hyperfine(f"{shell('start')} && {shell('flow')} && {shell('stop')}", args.cold, 0, out / "cold.json", env)
        subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
        return result

    passes = {task: 0 for task in check.TASKS}
    errors, flows = {}, []
    for _ in range(args.checked):
        expected = http(base + "/__run/new", post=True)
        began = time.perf_counter()
        ran = subprocess.run(cmd("flow"), env=env, capture_output=True, text=True, timeout=600)
        took = time.perf_counter() - began
        log = http(base + "/__run/log")
        try:
            answers = json.loads((out / "answers.json").read_text())
        except (OSError, ValueError):
            answers = {"errors": {"flow": (ran.stderr or "no answers written").strip()[-300:]}}
        verdict = check.check(expected, log, answers)
        for task in check.TASKS:
            passes[task] += bool(verdict[task])
            if not verdict[task]:
                reason = answers.get("errors", {}).get(task) or answers.get("errors", {}).get("flow") or ("wrong or missing answer" if task != "screenshot" else verdict["_notes"]["screenshot"])
                errors.setdefault(task, {}).setdefault(reason[:300], 0)
                errors[task][reason[:300]] += 1
        steps = json.loads((out / "steps.json").read_text()) if (out / "steps.json").exists() else []
        flows.append({"seconds": round(took, 3), "bytes": sum(s["bytes"] for s in steps), "actions": len(steps), "passed": sum(bool(verdict[t]) for t in check.TASKS)})
    result["checked_runs"] = args.checked
    result["passes"] = passes
    result["errors"] = errors
    result["all_tasks_passed_runs"] = sum(f["passed"] == len(check.TASKS) for f in flows)
    result["bytes_per_flow_median"] = int(statistics.median(f["bytes"] for f in flows))
    result["actions_per_flow"] = int(statistics.median(f["actions"] for f in flows))

    pids = scope_pids(unit)
    result["memory_pss_mib"] = pss_mib(pids)
    result["processes"] = len(pids)

    result["warm"] = hyperfine(shell("flow"), args.timed, 2, out / "warm.json", env)

    sizes = subprocess.run(cmd("sizes"), env=env, capture_output=True, text=True, timeout=300)
    try:
        result["page_bytes"] = json.loads(sizes.stdout.strip().splitlines()[-1])
        result["page_complete"] = json.loads((out / "sizes.json").read_text())["complete"]
    except (ValueError, IndexError, KeyError, OSError):
        result["page_bytes_error"] = (sizes.stderr or sizes.stdout).strip()[-300:]

    result.update(header_probe(cmd, env, base))

    subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
    time.sleep(1)
    left = scope_pids(unit)
    result["processes_left_after_stop"] = len(left)
    if left:
        subprocess.run(["systemctl", "--user", "kill", unit], capture_output=True)

    result["cold"] = hyperfine(f"{shell('start')} && {shell('flow')} && {shell('stop')}", args.cold, 0, out / "cold.json", env)
    subprocess.run(cmd("stop"), env=env, capture_output=True, timeout=120)
    return result


def machine():
    cpu = next((line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")), "")
    mem = next(int(line.split()[1]) for line in open("/proc/meminfo") if line.startswith("MemTotal"))
    return {"cpu": cpu, "cores": os.cpu_count(), "memory_gib": round(mem / 1048576), "os": platform.freedesktop_os_release().get("PRETTY_NAME", ""), "kernel": platform.release(),
            "load_average_at_start": os.getloadavg()[0]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--checked", type=int, default=20, help="flows checked against the site's record")
    ap.add_argument("--timed", type=int, default=10, help="hyperfine runs of the warm flow")
    ap.add_argument("--cold", type=int, default=5, help="hyperfine runs of start + flow + stop")
    ap.add_argument("--header-only", action="store_true", help="keep the results already in results/ and run the header probe again")
    ap.add_argument("--sizes-only", action="store_true", help="keep the results already in results/ and measure the page reads again")
    ap.add_argument("--timing-only", action="store_true", help="keep the checked results already in results/ and take the two timings again")
    args = ap.parse_args()
    if "BENCH_IN_SLICE" not in os.environ:
        # Run inside one systemd slice. Its CPU weight is raised below, so other work on the machine disturbs the timing less.
        os.execvpe("systemd-run", ["systemd-run", "--user", "--scope", "--quiet", "--slice", SLICE, "--", sys.executable, *sys.argv], os.environ | {"BENCH_IN_SLICE": "1"})
    if not shutil.which(HYPERFINE[0]):
        sys.exit("hyperfine is not on PATH; install it or set BENCH_HYPERFINE")
    tools = [t for t in json.loads((ROOT / "tools.json").read_text()) if not args.ids or t["id"] in args.ids]
    port = free_port()
    server = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--port", str(port)], stdout=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            http(base + "/__run/new", post=True)
            break
        except OSError:
            time.sleep(0.1)
    (ROOT / "results").mkdir(exist_ok=True)
    weighted = subprocess.run(["systemctl", "--user", "set-property", "--runtime", SLICE, "CPUWeight=10000"], capture_output=True).returncode == 0
    (ROOT / "results" / "machine.json").write_text(json.dumps(machine() | {"cpu_weight_raised": weighted}, indent=1))
    try:
        for tool in tools:
            print(f"== {tool['id']}", flush=True)
            result = run_tool(tool, base, args)
            (ROOT / "results" / f"{tool['id']}.json").write_text(json.dumps(result, indent=1))
            if "start_error" in result:
                print("   start failed:", result["start_error"][-200:])
                continue
            if args.header_only:
                print("   header:", result["header"])
                continue
            if args.sizes_only:
                print("   ", result.get("page_bytes"), result.get("page_complete"))
                continue
            if args.timing_only:
                print(f"   warm {result['warm'].get('median')} s  cold {result['cold'].get('median')} s  load {result['load_average_at_start']:.1f}")
                continue
            print(f"   passes {result['passes']}  all-pass runs {result['all_tasks_passed_runs']}/{args.checked}")
            print(f"   warm {result['warm'].get('median')} s  cold {result['cold'].get('median')} s  memory {result['memory_pss_mib']} MiB  bytes {result['bytes_per_flow_median']}  header: {result['header']}")
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
