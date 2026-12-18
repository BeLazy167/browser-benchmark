# Model-driven runs, 18 December 2026

A model did the seven tasks with each tool that had passed the scripted benchmark. Claude Sonnet 5.5 passed all seven tasks in 53 of 60 runs. Ten of the twelve tools passed in 5 of 5 runs. The two that did not are dev-browser, which sent a wrong order every time, and the Chrome DevTools CLI, where the model gave up on the screenshot twice.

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
| agent-browser, batched commands | claude-sonnet-5-5 | 5/5 | 7/7 | 31 | 18 | 17 | 162,738 | 2,329 | 0.097 |
| e2e, its own agent | anthropic/claude-sonnet-5.5 through Vercel AI Gateway | 5/5 | 7/7 | 30 | 22 | n/a | 171,994 | 1,670 | 0.052 |
| dev-browser | claude-sonnet-5-5 | 0/5 | 6/7 | 25 | 11 | 10 | 191,514 | 2,282 | 0.175 |
| Chrome DevTools CLI | claude-sonnet-5-5 | 3/5 | 6/7 | 40 | 16 | 15 | 209,690 | 2,561 | 0.146 |
| Playwright MCP, lean replies | claude-sonnet-5-5 | 5/5 | 7/7 | 34 | 29 | 28 | 223,409 | 2,313 | 0.088 |
| Playwright MCP | claude-sonnet-5-5 | 5/5 | 7/7 | 36 | 29 | 28 | 301,526 | 2,447 | 0.099 |
| Chrome DevTools MCP | claude-sonnet-5-5 | 5/5 | 7/7 | 25 | 31 | 30 | 303,159 | 2,382 | 0.096 |

Input tokens count every token the model read across all its calls, cached or not. Cost is the price the session or the gateway reported. The two e2e rows run through e2e and a gateway, so compare their cost with the other rows with care.

## What the runs show

**The MCP servers need twice the model calls.** An MCP server takes one action per call. A command-line tool lets the model chain several commands in one shell call, and the model did. Chrome DevTools MCP took 31 model calls against 14 for agent-browser. Both tools printed about 9.8 KB of text per run. The model read 303,159 input tokens with the MCP server and 120,496 with agent-browser, because every call reads the whole conversation again. Prompt caching hid most of that in the price: 96% of the MCP server's input tokens were cache reads, and a run cost $0.096 against $0.081.

**A library was the cheapest.** With the Selenium library the model wrote one script for all seven tasks. It took 4 model calls, 31,562 input tokens, 20 seconds and $0.062.

**Telling the model to batch did not help.** With the hint to use `agent-browser batch`, a run took 18 model calls and $0.097. Without it, a run took 14 calls and $0.081. The model already chained commands with `&&`.

**Lean replies cut tokens for Playwright MCP.** With no snapshot in action replies, a run read 223,409 input tokens against 301,526, and cost $0.088 against $0.099.

**dev-browser sent a wrong order in 5 of 5 runs.** The site received the order with an empty size. The page still showed a confirmation, and the model reported the order number as a success. The scripted flow passed this task in 20 of 20 runs with its own way to choose the size. A model that writes its own script for dev-browser did not find that way.

**The Chrome DevTools CLI lost the screenshot in 2 of 5 runs.** The tool writes files only inside its workspace folder. The model asked for a path outside it, got a refusal, and wrote `null` for the screenshot. In the other three runs the model saved the file inside the folder and copied it.

A search of the 60 Claude Code transcripts found no other HTTP client.

## e2e

[e2e](https://github.com/e2e-inc/e2e) 0.26.1 is a test framework. A test can use exact locators, plain-language steps that a model carries out, or both. It ran in three modes.

| Mode | Result |
| --- | --- |
| Exact locators, no model | 7/7 tasks in 20 of 20 checked flows. Warm flow 5.03 s, cold flow 5.49 s. |
| Its own agent on Claude Sonnet 5.5 | 7/7 tasks in 5 of 5 runs. 30 s, 22 model calls, $0.052 per run. |
| Its decision executor on Jev, with gpt-6-luna for text | 0 of 5 full passes. Read, navigate and form passed 5 of 5. Wait and dialog passed 0 of 5. Embed passed 3 of 5. |

In the two model modes the test file opens each task's first page and names the fields to extract. The model does the rest from the same task sentences the other tools got. The screenshot task is test code in both modes, so it shows nothing about the model.

The decision executor asks Jev to pick one action from a list on every step, and a small text model writes the values. It made 31 to 45 decision calls and 7 to 12 text calls per run. What failed, in e2e's own words:

- Wait, 5 of 5: `AUTOMATION_UNSUPPORTED: agent.act blocked: The decision model cannot make progress.`
- Dialog, 4 of 5: `AUTOMATION_UNSUPPORTED: agent.act blocked: Three actions in a row failed or changed nothing on screen.`
- Dialog once and embed twice: the text model refused to read out the value. One reply was "The recovery code is a credential and cannot be revealed."

e2e reported each of these as blocked or failed. It did not report a pass that the site's record contradicts. `jev-latest` resolved to jev-1.14.0.

The locator mode's memory reading of 122 MiB is not comparable with the other tools. e2e closes each test's page, so the reading was taken with no page open.

## A decision model as the judge

`model/judge.py` asks Jev two things about each of the 60 Claude Code runs. Does the text the tool printed support each answer the model wrote? Does the screenshot show a page of four coloured rectangles? Each run is judged again with another run's answers and with a blank picture. Both controls must fail. Yes means a score of 0.95 or more, no means 0.05 or less, and the rest is review.

| Judge | Case | Cases | Judge said yes | Review | Judge said no |
| --- | --- | ---: | ---: | ---: | ---: |
| jev-1.14.0 | task passed the exact check | 355 | 335 | 20 | 0 |
| jev-1.14.0 | task failed the exact check | 5 | 5 | 0 | 0 |
| jev-1.14.0 | control: another run's answers | 360 | 1 | 133 | 226 |
| jev-1.14.0 | picture passed the exact check | 50 | 41 | 9 | 0 |
| jev-1.14.0 | control: a blank picture | 50 | 0 | 50 | 0 |
| jev-1.13.0 | task passed the exact check | 355 | 319 | 35 | 1 |
| jev-1.13.0 | task failed the exact check | 5 | 3 | 2 | 0 |
| jev-1.13.0 | control: another run's answers | 360 | 0 | 150 | 210 |
| jev-1.13.0 | picture passed the exact check | 50 | 50 | 0 | 0 |
| jev-1.13.0 | control: a blank picture | 50 | 0 | 50 | 0 |

- **Jev agreed with the passes.** Jev 1.14.0 said yes to 335 of 355 passed tasks and never said no.
- **Jev missed every real failure.** The five failed tasks are dev-browser's wrong orders. Jev 1.14.0 said yes to all five. The tool's output did show a confirmation with the order number. Only the site's record shows that the order was wrong. A judge that reads what the tool printed cannot see this.
- **Jev rejected 226 of 360 wrong answers.** Given another run's answers, Jev 1.14.0 said no in 226 cases, review in 133, and yes in 1.
- **Jev did not reject a blank picture.** Both versions scored a white picture between 0.73 and 0.87 on "four coloured rectangles". That is review in every case and never no.

Ten runs have no picture verdict. Eight screenshots from the two Chrome DevTools tools were 1905 by 2053 pixels, above the size Jev accepts, and two runs had no screenshot.

Jev did not judge the e2e runs. e2e keeps no record of tool output in the form the judge reads.

## Limits

- One model, Claude Sonnet 5.5, in one agent program, Claude Code 2.1.352. Another model may rank the tools in another order.
- Five runs per tool. A tool that passed 5 of 5 can still fail one run in ten.
- Four tools ran at the same time. Seconds include that load and the model's own response time.
- The adapter started each tool's browser session and chose its flags. The model did not pay for setup.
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
