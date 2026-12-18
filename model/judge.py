#!/usr/bin/env python3
"""A second opinion on each model-driven run from a decision model (TypeSafe Jev), next to check.py's exact verdict.

    TYPESAFE_API_KEY=... python3 model/judge.py [ids...] [--model jev-latest]

Jev reads what the tool printed during the run and the answers the model wrote, and says for each task whether
that output supports the answer. It also looks at the screenshot. Each run is judged twice: with its own answers,
and with the answers of a different run (and a blank picture) as a control that must fail. check.py still decides
what passed. This measures how often a cheap judge that cannot see the site's record agrees with it.
Writes results-model/judge.json, or the name given with --save.
"""
import argparse
import base64
import json
import os
import struct
import sys
import urllib.error
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402

API = "https://api.typesafe.ai/v1/systemone"
QUESTIONS = {
    "read": "Does `browser_output` show a catalog in which the Bracket costs exactly the price in `answers.read_price`?",
    "navigate": "Does `browser_output` show a changelog whose latest release is exactly the version in `answers.navigate_release`?",
    "form": "Does `browser_output` show an order confirmation whose order number is exactly `answers.form_order`?",
    "wait": "Does `browser_output` show an inventory list, after more items loaded, whose last item is exactly `answers.wait_last_item`?",
    "dialog": "Does `browser_output` show the recovery code `answers.dialog_code`, and later a message that the code was accepted?",
    "embed": "Does `browser_output` show a frame token equal to `answers.embed_frame` and a shadow token equal to `answers.embed_shadow`?",
}
PICTURE = "a picture of a web page made of four solid coloured rectangles, one in each quarter of the picture?"
LIMIT, LONG = 600_000, 150_000  # characters of tool output sent; above LONG the request asks for the long context


def private(text):
    """Folder names of this machine do not leave it."""
    return text.replace(str(ROOT), ".").replace(str(Path.home()), "~")


def tool_output(run):
    parts = []
    for line in (run / "transcript.jsonl").read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        blocks = event.get("message", {}).get("content", []) if event.get("type") == "user" else []
        for block in blocks if isinstance(blocks, list) else []:
            if block.get("type") == "tool_result":
                content = block.get("content")
                parts.append(content if isinstance(content, str) else "\n".join(b.get("text", "") for b in content or [] if b.get("type") == "text"))
    return private("\n---\n".join(parts))


def blank_png(width=1280, height=720):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\x00" + b"\xff" * width * 3) * height
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def ask(key, body, headers=()):
    request = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", **dict(headers)})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        return {"error": f"HTTP {error.code}: {error.read().decode('utf-8', 'replace')[:300]}"}
    return {name: round(answer["noul"], 3) for name, answer in reply["answers"].items()} | {"_model": reply.get("model")}


def judge(key, model, run, answers, other):
    text = tool_output(run)
    cut = text[:LIMIT]
    headers = [("TypeSafe-Danger-Zone-Long-Context", "true")] if len(cut) > LONG else []
    questions = {name: {"type": "noul", "instructions": words} for name, words in QUESTIONS.items()}
    clean = lambda a: {k: (private(str(v)) if isinstance(v, str) else v) for k, v in a.items() if k != "errors"}
    out = {"output_chars": len(text), "cut": len(text) > LIMIT}
    out["own"] = ask(key, {"model": model, "state": {"answers": clean(answers), "browser_output": cut}, "questions": questions}, headers)
    out["control"] = ask(key, {"model": model, "state": {"answers": clean(other), "browser_output": cut}, "questions": questions}, headers)
    shot = run / "shot.png"
    try:
        width, height, _, _ = check.png_pixels(shot)
    except Exception as error:
        out["picture"] = {"error": f"no usable picture: {error}"[:200]}
        return out
    if not (256 <= width <= 1568 and 256 <= height <= 1568):
        out["picture"] = {"error": f"{width}x{height} is outside the sizes Jev accepts"}
        return out
    # One request per picture, with the same question, so the blank picture is judged without the real one in view.
    look = lambda data: ask(key, {
        "model": model, "state": {"screenshot": "bench-shot"},
        "assets": {"bench-shot": {"type": "image", "format": "png", "data_base64": base64.b64encode(data).decode()}},
        "questions": {"screenshot": {"type": "noul", "instructions": "Is `screenshot` " + PICTURE}}},
        [("TypeSafe-Danger-Zone-Images", "true")])
    own, blank = look(shot.read_bytes()), look(blank_png(width, height))
    out["picture"] = {"error": own.get("error") or blank["error"]} if "error" in own or "error" in blank else own | {"control": blank["screenshot"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--model", default="jev-latest")
    ap.add_argument("--runs", default=str(ROOT / "out-model"))
    ap.add_argument("--results", default=str(ROOT / "results-model"))
    ap.add_argument("--save", default="judge.json", help="file name in the results folder; it must start with judge")
    args = ap.parse_args()
    key = os.environ.get("TYPESAFE_API_KEY", "").strip()
    if not key:
        sys.exit("set TYPESAFE_API_KEY")
    runs = []
    for result in sorted(Path(args.results).glob("*.json")):
        if result.name.startswith("judge"):
            continue
        data = json.loads(result.read_text())
        if args.ids and data["id"] not in args.ids:
            continue
        for n, scored in enumerate(data["runs"], 1):
            folder = Path(args.runs) / data["id"] / f"run-{n}"
            if "tasks" in scored and (folder / "answers.json").exists() and (folder / "transcript.jsonl").exists():
                runs.append((data["id"], n, folder, scored["tasks"], json.loads((folder / "answers.json").read_text())))
    if len(runs) < 2:
        sys.exit("the control needs the answers of a second run; judge at least two runs")
    judged = []
    for i, (tid, n, folder, tasks, answers) in enumerate(runs):
        other = runs[(i + 1) % len(runs)][4]  # another run's answers: its values differ, so the output must not support them
        verdict = judge(key, args.model, folder, answers, other)
        judged.append({"id": tid, "run": n, "exact": tasks} | verdict)
        print(tid, n, {k: verdict[k] for k in ("own", "control", "picture")}, flush=True)
        Path(args.results, args.save).write_text(json.dumps({"model": args.model, "runs": judged}, indent=1))


if __name__ == "__main__":
    main()
