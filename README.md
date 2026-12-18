# Browser tool benchmark

Measure whether a browser tool for coding agents does the task, then measure what it costs. This project runs agent-browser, Playwright MCP, Playwright CLI, Chrome DevTools MCP, dev-browser, Browser Use CLI, browse, PinchTab, Playwriter, Octop Browser, browser-control, two plain libraries, the e2e test framework, and the Firefox, Obscura, Lightpanda and Crane engines through the same seven tasks on one local test site. A scripted flow measures each tool alone. A second run lets a model do the tasks and counts its calls, tokens and cost.

[Results](#reported-results) · [Model-driven runs](#a-model-does-the-tasks) · [Quick start](#quick-start) · [December report](docs/REPORT-2026-12-17.md) · [Method](docs/METHOD.md) · [MIT license](LICENSE)

## Reported results

![December 2026 results. Median seconds per seven-task flow and memory per tool. Thirteen configurations passed all seven tasks in every checked run.](docs/assets/results-2026-12-18.png)

The December 17 run covered **25 tool configurations**, with 20 checked flows, 10 timed warm flows and 3 timed cold flows each. e2e joined on December 18 with the same settings. A task passes only when the test site's own record of requests confirms it.

Tools that passed all seven tasks in 20 of 20 checked runs:

| Tool | Warm flow, s | Cold flow, s | Memory, MiB | Bytes read per flow |
| --- | ---: | ---: | ---: | ---: |
| agent-browser 0.45.0 | 2.16 | 2.92 | 359 | 7,929 |
| Selenium library 4.55.0 | 2.43 | 3.33 | 488 | 6,241 |
| Firefox 162 through agent-browser | 2.77 | 4.72 | 677 | 8,163 |
| dev-browser 1.0.0 | 4.09 | 4.64 | 351 | 8,528 |
| Chrome DevTools MCP 1.17.0 | 5.00 | 5.96 | 415 | 11,729 |
| e2e 0.26.1, exact locators, no model | 5.03 | 5.49 | 122, no page open | 5,994 |
| Playwright MCP 0.0.88 | 8.54 | 9.36 | 564 | 20,032 |
| Chrome DevTools CLI 1.17.0 | 9.78 | 10.37 | 417 | 14,050 |
| Browser Use CLI 1.0.12 | 11.37 | 22.56 | 497 | 7,006 |
| browse 0.12.0 (Stagehand CLI) | 13.91 | 14.98 | 663 | 13,916 |
| Playwright CLI 0.1.27 | 22.89 | 22.74 | 433 | 19,293 |

Two variants also passed everything: agent-browser with batched commands (2.13 s) and Playwright MCP with lean replies (8.71 s).

Engines without Chrome's renderer were smaller and faster, and each failed a task:

| Engine | Tasks always passed | Warm flow, s | Memory, MiB | What failed |
| --- | ---: | ---: | ---: | --- |
| Lightpanda 1.0.9 | 5/7 | 1.59 | 48 | The screenshot is white. The iframe text is missing from the snapshot. |
| Obscura 0.2.9 | 6/7 | 1.97 | 66 | The iframe and shadow root text are missing from the snapshot. |
| Crane 0.1.0 | 6/7 | 4.30 | 71 | It refuses screenshots by design. |

Compare what passed before you compare speed. A tool that fails a task fast finishes sooner. The slow tools here are slow because of a fixed wait after each click, or because each command starts a new process, and the [report](docs/REPORT-2026-12-17.md) shows which. One small site on one shared workstation does not establish a general winner.

The report also covers the tools that passed fewer tasks (PinchTab, Playwriter, Octop Browser, browser-control, the Playwright library), Ardia, how many bytes each tool makes an agent read, which tools can keep a header on one site, and [exact tool versions](tool-lock.json).

## A model does the tasks

On December 18, Claude Sonnet 5.5 did the same seven tasks with each of the twelve configurations that passed on December 17, five runs each, in a clean Claude Code session. The model got the task wording in [model/TASKS.md](model/TASKS.md) and the name of the tool. The site's record decided what passed.

| Tool | Full passes | Seconds | Model calls | Input tokens | Cost per run, USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selenium library | 5/5 | 20 | 4 | 31,562 | 0.062 |
| Browser Use CLI | 5/5 | 32 | 11 | 87,770 | 0.084 |
| Playwright CLI | 5/5 | 42 | 13 | 108,329 | 0.086 |
| agent-browser | 5/5 | 24 | 14 | 120,496 | 0.081 |
| Firefox, through agent-browser | 5/5 | 24 | 15 | 123,072 | 0.084 |
| browse (Stagehand CLI) | 5/5 | 34 | 16 | 138,245 | 0.093 |
| dev-browser | 1/5 | 21 | 9 | 151,879 | 0.108 |
| agent-browser, batched commands | 5/5 | 31 | 18 | 162,738 | 0.097 |
| Playwright MCP, lean replies | 5/5 | 34 | 29 | 223,409 | 0.088 |
| Chrome DevTools CLI | 5/5 | 46 | 17 | 228,137 | 0.150 |
| Playwright MCP | 5/5 | 36 | 29 | 301,526 | 0.099 |
| Chrome DevTools MCP | 5/5 | 25 | 31 | 303,159 | 0.096 |

- The MCP servers took about twice the model calls of the command-line tools, because a shell call can chain several commands. The model read 223,409 to 303,159 input tokens per run with them against 120,496 with agent-browser. Prompt caching kept the price close.
- Eleven tools passed all seven tasks in 5 of 5 runs. dev-browser sent an order with an empty size in 4 of 5 runs, and the model reported success each time.
- e2e's own agent on Sonnet 5.5 passed 5 of 5 runs in 30 seconds. Its decision executor on TypeSafe Jev passed 0 of 5. It could not do the wait task or the dialog task.
- Jev 1.14.0 as a judge of the tool's printed output said yes to 337 of 356 passed tasks, and yes to all four failed ones. The failures show only in the site's record.

The [model-run report](docs/MODEL-RUNS-2026-12-18.md) has the full tables, the e2e modes, the Jev verdicts and the limits. One model, five runs per tool, one small site.

## How the benchmark works

```mermaid
flowchart TD
    A[Test site with new random values per run] --> B[One flow of seven tasks]
    B --> C[Adapter: nine actions mapped onto one tool]
    C --> D[The tool drives its browser]
    D --> A
    A --> E[The site's record of every request]
    C --> F[Answers read from the tool's own snapshot text]
    E --> G[check.py: pass or fail per task]
    F --> G
    G --> H[results/ and docs/results-DATE.json]
```

- `server.py` serves the site under `site/` and records every request.
- `adapters/common.py` holds the flow. `adapters/<tool>.py` maps nine actions onto one tool. [adapters/README.md](adapters/README.md) is the contract.
- `check.py` holds every pass rule. Adapters hold none.
- `bench.py` runs the checked flows, reads memory, times the warm and cold flow with hyperfine, measures page reads, and probes header scope.
- `summarize.py` writes the aggregate file, the tables and the chart.
- `model_run.py` lets a model do the tasks with a tool, and `model/judge.py` asks a decision model for a second verdict. `e2e/` holds the e2e project.

## Share the findings

Share [the repository](https://github.com/BeLazy167/browser-benchmark), the [December result image](docs/assets/results-2026-12-18.png), or the [December report](docs/REPORT-2026-12-17.md). Keep the limits with the numbers. Suggested text:

> On December 17 we ran 25 browser-tool configurations for coding agents through the same seven tasks on a local test site, with pass or fail decided by the site's own request record. Twelve passed everything in 20 of 20 runs. Among them one flow took from 2.2 s to 22.9 s, mostly because of each tool's fixed wait after a click. Lightpanda, Obscura and Crane used 48 to 71 MiB against 281 to 715 MiB for the rest, and each failed one or two tasks. One site, one workstation, scripted steps only. https://github.com/BeLazy167/browser-benchmark

## Requirements

The runner targets **Linux with systemd user sessions and cgroup v2**. It starts each tool in its own systemd scope to find every process the tool leaves running, and it reads their memory from `/proc`. macOS and Windows need another way to do both.

Install Python 3.11 or newer, [hyperfine](https://github.com/sharkdp/hyperfine), Node.js for the npm-based tools, and [uv](https://docs.astral.sh/uv/) for the Python-based tools and the chart.

[tool-lock.json](tool-lock.json) lists the version, source and install command of every tool in the December run. Tools install under `tools/`, which Git ignores. Checksums verify download integrity, not the absence of malicious behavior. These were the latest releases checked on December 17, 2026, and the pins preserve that run.

## Quick start

```sh
git clone https://github.com/BeLazy167/browser-benchmark.git
cd browser-benchmark
npm install -g agent-browser@0.45.0 && agent-browser install
npm install --prefix tools @playwright/mcp@0.0.88 chrome-devtools-mcp@1.17.0
```

Check one tool by hand. Each line ends with seven digits, one per task: read, navigate, form, wait, dialog, screenshot, embed.

```sh
python3 server.py --port 8931 &
./try.sh adapters/agent_browser.py chrome 5
./try.sh adapters/mcp.py playwright 5
```

Run the benchmark for the tools you installed, then build the tables and chart:

```sh
python3 bench.py agent-browser-chrome mcp-playwright mcp-devtools
uv run --with matplotlib python3 summarize.py --date 2026-12-17 --chart
```

Let a model do the tasks with a tool. This needs the `claude` command, signed in:

```sh
python3 model_run.py agent-browser-chrome --runs 3
python3 summarize.py --date 2026-12-18 --model
```

`bench.py` with no names runs every entry in [tools.json](tools.json). An entry whose tool is not installed is recorded as "did not start". Results go to `results/<id>.json`, and `summarize.py` writes `docs/results-<date>.json`.

Every Chrome-based adapter uses the Chrome for Testing that `agent-browser install` downloads. Set `BENCH_CHROME_BIN` to use another Chrome. The Firefox, Obscura, Lightpanda and Crane entries read their binary paths from the `env` field of their entry in `tools.json`.

## Add a tool

1. Install it under `tools/<name>/` and add its version to `tool-lock.json`.
2. Write `adapters/<name>.py` from [adapters/README.md](adapters/README.md). Use the tool the way its own guide for agents says.
3. Run `./try.sh adapters/<name>.py <variant> 5` until the pass string stops changing. Do not weaken a task to make it pass.
4. Add an entry to `tools.json` and run `python3 bench.py <id>`.

## Not measured

- How well other models use each tool. The model-driven run used one model, and only the twelve configurations that had passed the scripted flow.
- Sites with logins, bot detection, heavy scripts or slow networks.
- Tools that need a browser extension paired by hand, tools with no stable release, and tools where a model picks the steps. The [report](docs/REPORT-2026-12-17.md#not-run) lists each one.

## More

- [Report, 17 December 2026](docs/REPORT-2026-12-17.md)
- [Model-driven runs, 18 December 2026](docs/MODEL-RUNS-2026-12-18.md)
- [Method and limits](docs/METHOD.md)
- [Tool research](docs/TOOLS-2026-12-17.md) and [technique research](docs/TECHNIQUES-2026-12-17.md), written before the run and not edited after it
