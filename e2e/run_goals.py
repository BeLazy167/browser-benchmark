"""Run one seven-task e2e model trial on a site already reset by the caller."""
import argparse
import json
import os
import time
from pathlib import Path

from runner import browser, run


def credentials(mode):
    """The keys e2e needs, from the environment: the Vercel AI Gateway key, and the TypeSafe key for Jev."""
    names = ["AI_GATEWAY_API_KEY"] + (["TYPESAFE_AI_API_KEY"] if mode == "jev" else [])
    if missing := [name for name in names if not os.getenv(name)]:
        raise SystemExit("set " + " and ".join(missing))
    return {name: os.environ[name] for name in names}


def metrics(report, mode):
    """Count logical calls, including failed steps. Never charge a market estimate as spend."""
    results = json.loads(report.read_text())["run"]["results"]
    tasks, steps = {}, []
    for result in results:
        if not result["selected"]:
            continue
        task = result["titlePath"][-1]
        attempts = result["attempts"]
        records = [step for attempt in attempts for step in attempt["steps"]]
        steps.extend(step for step in records if step["kind"] == "agent")
        if any(step["status"] == "blocked" for step in records) or not attempts:
            tasks[task] = "blocked"
        else:
            tasks[task] = "passed" if result["status"] == "passed" else "failed"

    calls = sum(step["metrics"]["modelCalls"] for step in steps)
    models = [step["model"] for step in steps if step.get("model")]
    measured = (sum(model["calls"] for model in models) == calls
                and all(model["tokenAccounting"] == "provider" for model in models))
    trace = report.with_name("ai-trace.json")
    text = json.loads(trace.read_text())["steps"] if trace.exists() else []
    # The executor attributes whole mixed steps to Jev. The AI trace includes
    # the gateway's text generations in those steps, but no decision calls.
    split = {}
    if mode == "jev":
        count = len(text) if trace.exists() else None
        split = {"text_model_calls": count, "decision_model_calls": calls - count if count is not None else None}

    costs = []
    for entry in text:
        output = json.loads(entry["output"] or "{}")
        gateway = output.get("providerMetadata", {}).get("gateway", {})
        if gateway.get("cost") is not None:
            costs.append(float(gateway["cost"]))
    # A zero gateway bill may use a separate provider key. Its bill is unknown.
    return {"model_calls": calls,
            "input_tokens": sum(m["inputTokens"] for m in models) if measured else None,
            "output_tokens": sum(m["outputTokens"] for m in models) if measured else None,
            "cost_usd": sum(costs) if len(costs) == calls and costs and min(costs) > 0 else None,
            "tasks_reported": tasks, "report": str(report), **split}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["llm", "jev"])
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    keys = credentials(args.mode)
    start = time.perf_counter()
    with browser(out) as endpoint:
        report = run(args.mode, args.base, out, endpoint, keys)
    seconds = round(time.perf_counter() - start, 3)
    print(json.dumps({"seconds": seconds, **metrics(report, args.mode)}))


if __name__ == "__main__":
    main()
