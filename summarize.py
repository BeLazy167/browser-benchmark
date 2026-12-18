#!/usr/bin/env python3
"""Turn results/*.json into one aggregate file, Markdown tables and a chart.

    python3 summarize.py --date 2026-12-17            # writes docs/results-<date>.json and prints the tables
    uv run --with matplotlib python3 summarize.py --date 2026-12-17 --chart   # also docs/assets/results-<date>.png
    python3 summarize.py --date 2026-12-18 --model    # the model-driven runs: docs/model-results-<date>.json and two tables
"""
import argparse
import json
import statistics
from pathlib import Path

import check

ROOT = Path(__file__).resolve().parent
GROUPS = ["agent tool on Chrome", "library on Chrome", "other engine", "desktop browser"]
HEADINGS = {"agent tool on Chrome": "Agent tools on Chrome", "library on Chrome": "Plain libraries on Chrome", "other engine": "Other engines",
            "desktop browser": "Desktop browser"}


def load():
    tools = json.loads((ROOT / "tools.json").read_text())
    order = {t["id"]: i for i, t in enumerate(tools)}
    notes = {t["id"]: t["memory_note"] for t in tools if "memory_note" in t}  # a reading taken under other conditions says so
    rows = [json.loads(p.read_text()) for p in sorted((ROOT / "results").glob("*.json")) if p.name != "machine.json"]
    for r in rows:
        r["memory_note"] = notes.get(r["id"], "")
    return sorted((r for r in rows if r["id"] in order), key=lambda r: (GROUPS.index(r["group"]) if r["group"] in GROUPS else 9, order[r["id"]]))


def tasks_passed(r):
    """How many of the seven tasks passed in every checked run."""
    return sum(r["passes"][t] == r["checked_runs"] for t in check.TASKS)


def seconds(timing):
    return f"{timing['median']:.2f}" if timing.get("median") else "n/a"


def memory(r):
    # A desktop browser that was already running is not inside the tool's scope, so it has no reading.
    return "not measured" if r["group"] == "desktop browser" else f"{r['memory_pss_mib']:.0f}" + (f", {r['memory_note']}" if r.get("memory_note") else "")


def table(rows):
    lines = ["| Tool | Version | Tasks always passed | Full passes | Warm flow, s | Cold flow, s | Memory, MiB | Bytes read per flow |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        if "start_error" in r:
            lines.append(f"| {r['label']} | {r['version']} | did not start | | | | | |")
            continue
        warm, cold = r["warm"], r["cold"]
        lines.append(f"| {r['label']} | {r['version']} | {tasks_passed(r)}/7 | {r['all_tasks_passed_runs']}/{r['checked_runs']} | "
                     f"{seconds(warm)} | {seconds(cold)} | {memory(r)} | {r['bytes_per_flow_median']:,} |")
    return "\n".join(lines)


def task_table(rows):
    lines = ["| Tool | " + " | ".join(check.TASKS) + " |", "| --- |" + " ---: |" * len(check.TASKS)]
    for r in rows:
        if "start_error" not in r:
            lines.append(f"| {r['label']} | " + " | ".join(f"{r['passes'][t]}/{r['checked_runs']}" for t in check.TASKS) + " |")
    return "\n".join(lines)


def reading_table(rows):
    """Per tool: bytes loaded before acting, the default read of a 300-row page, and the smallest read that shows every row."""
    lines = ["| Tool | Before the first action | Default page read | Shows all 300 rows | Smallest read that shows all rows | Header for one site |",
             "| --- | ---: | ---: | --- | --- | --- |"]
    for r in rows:
        sizes = dict(r.get("page_bytes") or {})
        if not sizes:
            continue
        guide = sizes.pop("guide", None)
        complete = r.get("page_complete") or {}
        whole = [name for name in sizes if complete.get(name)]
        small = min(whole, key=sizes.get) if whole else None
        lines.append(f"| {r['label']} | {f'{guide:,}' if guide else 'not measured'} | {sizes['snapshot']:,} | {'yes' if complete.get('snapshot') else 'no'} | "
                     + (f"{sizes[small]:,} (`{small}`)" if small else "none") + f" | {r['header']} |")
    return "\n".join(lines)


def model_rows():
    rows = [json.loads(p.read_text()) for p in sorted((ROOT / "results-model").glob("*.json")) if not p.name.startswith("judge")]
    for r in rows:
        r["scored"] = [run for run in r["runs"] if "tasks" in run]
    middle = lambda r, key: statistics.median([run[key] for run in r["scored"] if run.get(key) is not None] or [0])
    return sorted((r for r in rows if r["scored"]), key=lambda r: middle(r, "input_tokens")), middle


def model_table():
    """One row per tool: a model did the seven tasks from model/TASKS.md with it. Medians over the scored runs."""
    rows, middle = model_rows()
    lines = ["| Tool | Driven by | Full passes | Tasks always passed | Seconds | Model calls | Tool calls | Input tokens | Output tokens | Cost per run, USD |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        runs = r["scored"]
        always = sum(all(run.get("tasks", {}).get(t) for run in r["runs"]) for t in check.TASKS)
        calls = f"{middle(r, 'tool_calls'):.0f}" if any("tool_calls" in run for run in runs) else "n/a"
        cost = f"{middle(r, 'cost_usd'):.3f}" if any(run.get("cost_usd") for run in runs) else "not reported"
        # A run that never started counts against the tool: the denominator is every run, scored or not.
        lines.append(f"| {r['label']} | {r['model']} | {sum(run['passed'] == 7 for run in runs)}/{len(r['runs'])} | {always}/7 | {middle(r, 'seconds'):.0f} | {middle(r, 'turns'):.0f} | "
                     f"{calls} | {middle(r, 'input_tokens'):,.0f} | {middle(r, 'output_tokens'):,.0f} | {cost} |")
    return "\n".join(lines)


def judge_table():
    """How a decision model's verdicts compare with check.py's. Yes is 0.95 or more, no is 0.05 or less, the rest is review."""
    band = lambda value: "review" if value is None else "yes" if value >= 0.95 else "no" if value <= 0.05 else "review"
    lines = ["| Judge | Case | Cases | Judge said yes | Review | Judge said no |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for path in sorted((ROOT / "results-model").glob("judge*.json")):
        data = json.loads(path.read_text())
        cases = {"task passed the exact check": [], "task failed the exact check": [], "control: another run's answers": [],
                 "picture passed the exact check": [], "picture failed the exact check": [], "control: a blank picture": []}
        for run in data["runs"]:
            for task in check.TASKS:
                if task == "screenshot":
                    if "error" not in run["picture"]:
                        cases["picture passed the exact check" if run["exact"][task] else "picture failed the exact check"].append(run["picture"]["screenshot"])
                        cases["control: a blank picture"].append(run["picture"]["control"])
                elif "error" not in run["own"] and "error" not in run["control"]:
                    cases["task passed the exact check" if run["exact"][task] else "task failed the exact check"].append(run["own"][task])
                    cases["control: another run's answers"].append(run["control"][task])
        model = next((run[k]["_model"] for run in data["runs"] for k in ("own", "picture") if run[k].get("_model")), data["model"])
        for name, values in cases.items():
            if values:
                count = lambda b: sum(band(v) == b for v in values)
                lines.append(f"| {model} | {name} | {len(values)} | {count('yes')} | {count('review')} | {count('no')} |")
    return "\n".join(lines)


def chart(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = [r for r in rows if "start_error" not in r and r["warm"].get("median") and r["group"] != "desktop browser"]
    rows.sort(key=lambda r: r["warm"]["median"], reverse=True)
    labels = [r["label"] for r in rows]
    colours = ["#2a9d8f" if tasks_passed(r) == 7 else "#e9c46a" if tasks_passed(r) >= 5 else "#d62828" for r in rows]
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 0.42 * len(rows) + 2.2), sharey=True)
    bars = left.barh(labels, [r["warm"]["median"] for r in rows], color=colours)
    for bar, r in zip(bars, rows):
        left.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f"  {r['warm']['median']:.2f} s, {tasks_passed(r)}/7 tasks", va="center", fontsize=9)
    left.set_xlabel("Seconds for one seven-task flow, session already running (median)")
    left.set_xlim(0, max(r["warm"]["median"] for r in rows) * 1.35)
    bars = right.barh(labels, [r["memory_pss_mib"] for r in rows], color="#264653")
    for bar, r in zip(bars, rows):
        right.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f"  {r['memory_pss_mib']:.0f} MiB" + (f", {r['memory_note']}" if r.get("memory_note") else ""), va="center", fontsize=9)
    right.set_xlabel("Memory of the tool and its browser (Pss, MiB)")
    right.set_xlim(0, max(r["memory_pss_mib"] for r in rows) * 1.25)
    fig.suptitle("Browser tools for coding agents: the same seven tasks on a local test site\nGreen: all 7 tasks passed in every checked run. Yellow: 5 or 6. Red: fewer.", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--chart", action="store_true")
    ap.add_argument("--model", action="store_true", help="the model-driven runs in results-model/ instead")
    args = ap.parse_args()
    if args.model:
        rows, _ = model_rows()
        for r in rows:
            r.pop("scored")
            for run in r["runs"]:
                run.pop("final", None)  # the model's last message is free text and can name local folders
        judges = [json.loads(p.read_text()) for p in sorted((ROOT / "results-model").glob("judge*.json"))]
        text = json.dumps({"tools": rows, "judges": judges}, indent=1).replace(str(ROOT), ".").replace(str(Path.home()), "~")
        (ROOT / "docs" / f"model-results-{args.date}.json").write_text(text)
        print(f"### A model does the tasks\n\n{model_table()}\n\n### A decision model as the judge\n\n{judge_table()}\n")
        raise SystemExit
    rows = load()
    machine = json.loads((ROOT / "results" / "machine.json").read_text())
    (ROOT / "docs").mkdir(exist_ok=True)
    # Published numbers carry no local paths.
    text = json.dumps({"machine": machine, "tools": rows}, indent=1).replace(str(ROOT), ".").replace(str(Path.home()), "~")
    (ROOT / "docs" / f"results-{args.date}.json").write_text(text)
    for group in GROUPS:
        part = [r for r in rows if r["group"] == group]
        if part:
            print(f"### {HEADINGS[group]}\n\n{table(part)}\n")
    print(f"### Tasks, passes out of checked runs\n\n{task_table(rows)}\n")
    print(f"### What an agent has to read, in bytes\n\n{reading_table(rows)}\n")
    if args.chart:
        (ROOT / "docs" / "assets").mkdir(parents=True, exist_ok=True)
        chart(rows, ROOT / "docs" / "assets" / f"results-{args.date}.png")
