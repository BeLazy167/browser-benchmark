"""Run e2e's locator tests against the same Chrome session for each warm flow."""
import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path

import common

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e"))
from runner import browser, run


class ChromeSession:
    """common.serve owns Chrome. Each e2e invocation attaches over CDP."""

    def __init__(self, variant):
        self.resources = ExitStack()

    def start(self):
        self.url = self.resources.enter_context(browser(Path.cwd()))

    def endpoint(self):
        return self.url

    def stop(self):
        self.resources.close()


def record(out, report):
    """Match the runner's timed screen.tree steps to the snapshots the test read."""
    errors, steps = {}, []
    snapshots = out / "trees.jsonl"
    sizes = iter(len(json.loads(line).encode()) for line in
                 (snapshots.read_text().splitlines() if snapshots.exists() else []))
    for test in report["results"]:
        if not test["selected"]:
            continue
        name = test["titlePath"][-1]
        for attempt in test["attempts"]:
            if error := attempt.get("error"):
                errors[name] = f'{error["code"]}: {error["message"]}'
                print(f"{name}: {errors[name]}", file=sys.stderr)
            for step in attempt["steps"]:
                read = step["api"] == "screen.tree" and step["status"] == "passed"
                steps.append({"task": name, "action": "snapshot" if read else step["api"],
                              "bytes": next(sizes) if read else 0, "ms": step["durationMs"]})
    answers = out / "answers.json"
    answers.write_text(json.dumps(json.loads(answers.read_text()) | {"errors": errors}, indent=1))
    (out / "steps.json").write_text(json.dumps(steps))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("verb", choices=["start", "flow", "stop", "sizes", "leak", "__serve__"])
    parser.add_argument("variant", nargs="?", choices=["locators"], default="locators")
    parser.add_argument("--variant", dest="named_variant", choices=["locators"])
    parser.add_argument("--secret", default="")
    parser.add_argument("--base", default="http://127.0.0.1:8931")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.verb == "start" and not (Path(__file__).resolve().parents[1] / "e2e/node_modules/.bin/e2e").exists():
        sys.exit("e2e is not installed; run: npm ci --prefix e2e")  # before Chrome starts, so the runner records "did not start"
    if args.verb in ("start", "stop", "__serve__"):
        sys.argv[1:] = [args.verb, args.variant, "--out", str(out)]
        if args.verb == "stop" and not Path(common.sock_path("e2e", args.variant)).exists():
            return
        return common.main(ChromeSession)

    endpoint = common.Remote(common.sock_path("e2e", args.variant)).endpoint()
    if args.verb == "leak":
        path = run("leak", args.base, out, endpoint, {"BENCH_E2E_HEADER": args.secret})
        if json.loads(path.read_text())["run"]["status"] != "passed":
            sys.exit(f"Header probe failed. See {path}")
        return print(json.dumps({"supported": True}))

    mode = "locators" if args.verb == "flow" else "sizes"
    report = json.loads(run(mode, args.base, out, endpoint).read_text())["run"]
    if mode == "locators":
        record(out, report)
    else:
        print(json.dumps(json.loads((out / "sizes.json").read_text())["bytes"]))


if __name__ == "__main__":
    main()
