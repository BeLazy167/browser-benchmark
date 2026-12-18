# Model-driven runs, 18 December 2026

A model did the seven tasks with each tool that had passed the scripted benchmark. Claude Sonnet 5.5 passed all seven tasks in 56 of 60 runs. Eleven of the twelve tools passed in 5 of 5 runs. The twelfth is dev-browser, which sent a wrong order in 4 of 5 runs.

This run also adds [e2e](https://e2e.com), a test framework with its own agent, and a decision model, TypeSafe Jev, as a second judge next to the site's record.

[Method](METHOD.md#model-driven-runs) · [Task wording](../model/TASKS.md) · [Raw numbers](model-results-2026-12-18.json)

## Results

Each row is five runs. Numbers are medians. A task passes only when the site's own record confirms it, as in the scripted benchmark.

| Tool | Driven by | Full passes | Tasks always passed | Seconds | Model calls | Tool calls | Input tokens | Output tokens | Cost per run, USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Selenium library | claude-sonnet-5-5 | 5/5 | 7/7 | 20 | 4 | 3 | 31,562 | 2,171 | 0.062 |
| e2e, its decision executor | jev-latest, with openai/gpt-6-luna for text | 0/5 | 4/7 | 35 | 53 | n/a | 64,307 | 3,782 | not reported |
| Browser Use CLI | claude-sonnet-5-5 | 5/5 | 7/7 | 32 | 11 | 10 | 87,770 | 2,498 | 0.084 |
| Playwright CLI | claude-sonnet-5-5 | 5/5 | 7/7 | 42 | 13 | 12 | 108,329 | 1,987 | 0.086 |
| agent-browser | claude-sonnet-5-5 | 5/5 | 7/7 | 24 | 14 | 13 | 120,496 | 1,804 | 0.081 |
| Firefox, through agent-browser | claude-sonnet-5-5 | 5/5 | 7/7 | 24 | 15 | 14 | 123,072 | 1,941 | 0.084 |
| browse (Stagehand CLI) | claude-sonnet-5-5 | 5/5 | 7/7 | 34 | 16 | 15 | 138,245 | 1,908 | 0.093 |
| dev-browser | claude-sonnet-5-5 | 1/5 | 6/7 | 21 | 9 | 8 | 151,879 | 2,136 | 0.108 |
| agent-browser, batched commands | claude-sonnet-5-5 | 5/5 | 7/7 | 31 | 18 | 17 | 162,738 | 2,329 | 0.097 |
| e2e, its own agent | anthropic/claude-sonnet-5.5 through Vercel AI Gateway | 5/5 | 7/7 | 30 | 22 | n/a | 171,994 | 1,670 | 0.052 |
| Playwright MCP, lean replies | claude-sonnet-5-5 | 5/5 | 7/7 | 34 | 29 | 28 | 223,409 | 2,313 | 0.088 |
| Chrome DevTools CLI | claude-sonnet-5-5 | 5/5 | 7/7 | 46 | 17 | 16 | 228,137 | 2,730 | 0.150 |
| Playwright MCP | claude-sonnet-5-5 | 5/5 | 7/7 | 36 | 29 | 28 | 301,526 | 2,447 | 0.099 |
| Chrome DevTools MCP | claude-sonnet-5-5 | 5/5 | 7/7 | 25 | 31 | 30 | 303,159 | 2,382 | 0.096 |

Input tokens count every token the model read across all its calls, cached or not. Cost is the price the session or the gateway reported, and it includes prompt caching between runs. The two e2e rows run through e2e and a gateway, so compare their cost with the other rows with care. In the two e2e rows the screenshot task is test code, so at most six of the seven tasks show the model's work.

## What the runs show

**The MCP servers need twice the model calls.** An MCP server takes one action per call. A command-line tool lets the model chain several commands in one shell call, and the model did. Chrome DevTools MCP took 31 model calls against 14 for agent-browser. Both tools printed about 9.8 KB of text per run. The model read 303,159 input tokens with the MCP server and 120,496 with agent-browser, because every call reads the whole conversation again. Prompt caching hid most of that in the price: 96% of the MCP server's input tokens were cache reads, and a run cost $0.096 against $0.081.

**A library was the cheapest of the Claude Code runs.** With the Selenium library the model wrote one script to look at the pages and one script to do the seven tasks. A run took 4 model calls, 31,562 input tokens, 20 seconds and $0.062.

**Telling the model to batch did not help.** With the hint to use `agent-browser batch`, a run took 18 model calls and $0.097. Without it, a run took 14 calls and $0.081. The model already chained commands with `&&`.

**Lean replies cut tokens for Playwright MCP.** With no snapshot in action replies, a run read 223,409 input tokens against 301,526, and cost $0.088 against $0.099.

**dev-browser sent a wrong order in 4 of 5 runs.** The site received the order with an empty size. The page still showed a confirmation, and the model reported the order number as a success. The scripted flow passed this task in 20 of 20 runs with its own way to choose the size. A model that writes its own script for dev-browser found that way once in five runs. An earlier batch of five runs sent the wrong order all five times. It was replaced when dev-browser was run again, after a test run deleted one of its transcripts.

**The Chrome DevTools CLI passed, at the highest cost of the tools that passed.** A run took 46 seconds and $0.150. The tool printed about 37 KB of text per run, against about 9.8 KB for the MCP server of the same package.

A search of the 60 Claude Code transcripts found no other HTTP client.

## e2e

[e2e](https://github.com/e2e-inc/e2e) 0.26.1 is a test framework. A test can use exact locators, plain-language steps that a model carries out, or both. It ran in three modes.

| Mode | Result |
| --- | --- |
| Exact locators, no model | 7/7 tasks in 20 of 20 checked flows. Warm flow 5.03 s, cold flow 5.49 s. |
| Its own agent on Claude Sonnet 5.5 | 7/7 tasks in 5 of 5 runs. 30 s, 22 model calls, $0.052 per run. |
| Its decision executor on Jev, with gpt-6-luna for text | 0 of 5 full passes. Read, navigate and form passed 5 of 5. Wait and dialog passed 0 of 5. Embed passed 3 of 5. |

The first run of e2e's own agent cost $0.092. The next four cost $0.050 to $0.052 each, because they reused the first run's prompt cache at the provider.

In the two model modes the test file opens each task's first page and names the fields to extract. The model does the rest from the same task sentences the other tools got. The screenshot task is test code in both modes, so it shows nothing about the model.

The decision executor asks Jev to pick one action from a list on every step, and a small text model writes the values. It made 31 to 45 decision calls and 7 to 12 text calls per run. What failed, in e2e's own words:

- Wait, 5 of 5: `AUTOMATION_UNSUPPORTED: agent.act blocked: The decision model cannot make progress.`
- Dialog, 4 of 5: `AUTOMATION_UNSUPPORTED: agent.act blocked: Three actions in a row failed or changed nothing on screen.`
- Dialog once and embed twice: the text model refused to read out the value. One reply was "The recovery code is a credential and cannot be revealed."

e2e reported each of these as blocked or failed. It did not report a pass that the site's record contradicts. `jev-latest` resolved to jev-1.14.0.

The locator mode's memory reading of 122 MiB is not comparable with the other tools. e2e closes each test's page, so the reading was taken with no page open.

## A decision model as the judge

`model/judge.py` asks Jev two things about each of the 60 Claude Code runs. Does the text the tool printed support each answer the model wrote? Does the screenshot show a page of four coloured rectangles? Each run is judged again with another run's answers, and a blank picture of the same size is judged with the same question. Both controls must fail. Yes means a score of 0.95 or more, no means 0.05 or less, and the rest is review.

| Judge | Case | Cases | Judge said yes | Review | Judge said no |
| --- | --- | ---: | ---: | ---: | ---: |
| jev-1.14.0 | task passed the exact check | 356 | 337 | 18 | 1 |
| jev-1.14.0 | task failed the exact check | 4 | 4 | 0 | 0 |
| jev-1.14.0 | control: another run's answers | 360 | 1 | 134 | 225 |
| jev-1.14.0 | picture passed the exact check | 50 | 35 | 15 | 0 |
| jev-1.14.0 | control: a blank picture | 50 | 0 | 0 | 50 |
| jev-1.13.0 | task passed the exact check | 356 | 317 | 38 | 1 |
| jev-1.13.0 | task failed the exact check | 4 | 0 | 4 | 0 |
| jev-1.13.0 | control: another run's answers | 360 | 0 | 150 | 210 |
| jev-1.13.0 | picture passed the exact check | 50 | 50 | 0 | 0 |
| jev-1.13.0 | control: a blank picture | 50 | 0 | 0 | 50 |

- **Jev agreed with the passes.** Jev 1.14.0 said yes to 337 of 356 passed tasks, review to 18, and no to 1.
- **Jev missed the real failures.** The four failed tasks are dev-browser's wrong orders. Jev 1.14.0 said yes to all four. Jev 1.13.0 scored them 0.86 to 0.94, which is review. The tool's output did show a confirmation with the order number. Only the site's record shows that the order was wrong. A judge that reads what the tool printed cannot see this.
- **Jev rejected 225 of 360 wrong answers.** Given another run's answers, Jev 1.14.0 said no in 225 cases, review in 134, and yes in 1.
- **Jev rejected every blank picture.** Both versions said no to all 50. Jev 1.13.0 said yes to all 50 real screenshots, and Jev 1.14.0 to 35, with 15 sent to review.

Ten runs have no picture verdict. The screenshots from the two Chrome DevTools tools were 1905 by 2053 pixels, above the size Jev accepts.

Jev's scores change a little between two passes over the same runs, so a second pass can move a few cases between yes and review.

Jev did not judge the e2e runs. e2e keeps no record of tool output in the form the judge reads.

## Limits

- One model, Claude Sonnet 5.5, in one agent program, Claude Code 2.1.352. Another model may rank the tools in another order.
- Five runs per tool. A tool that passed 5 of 5 can still fail one run in ten.
- Four tools ran at the same time. Seconds include that load and the model's own response time.
- The adapter started each command-line tool's browser session and chose its flags, so those rows do not include browser start. The MCP rows, the Selenium row and the e2e rows do include it, and the e2e rows also include closing Chrome.
- The model was told not to use another HTTP client. Each transcript was searched for one. Nothing stopped the model from using it.
- The same small local site as the scripted benchmark.

## Run it again

```sh
python3 model_run.py agent-browser-chrome mcp-playwright --runs 5

npm ci --prefix e2e
AI_GATEWAY_API_KEY=... TYPESAFE_AI_API_KEY=... python3 model_run.py e2e-agent-sonnet e2e-agent-jev --runs 5

TYPESAFE_API_KEY=... python3 model/judge.py --model jev-latest
python3 summarize.py --date 2026-12-18 --model
```

`model_run.py` needs the `claude` command, signed in. Results go to `results-model/`, and every transcript stays under `out-model/`.
