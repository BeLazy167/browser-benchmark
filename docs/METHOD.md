# Method

Read this before you compare two rows of a result table.

## What is measured

Every tool runs the same seven tasks against a small site served from this repository. The tasks are the
actions an agent repeats all day: read a value, follow links, fill a form, wait for late content, handle a
dialog, take a screenshot, and read embedded content.

| Task | What the tool must do | What makes it pass |
| --- | --- | --- |
| read | Open the catalog and report one part's price. | The price equals the one the site made for this run. |
| navigate | Click a link to a new page, then a link that changes the page without a load, and report the release shown. | The release matches, the site saw the first page load and the data request, and the site never saw a request for the second page. |
| form | Fill two text fields, choose from a list, tick a checkbox and a radio button, submit, and report the order number. | The order number matches and the site received the POST with exactly the expected body. |
| wait | Click a button whose data arrives 700 ms later and report the last new item. | The item name matches. |
| dialog | Open a modal dialog, read a code from it, close it, type the code into a field and confirm. | The site received the POST with this run's code. |
| screenshot | Save a PNG of a page that is four coloured quarters. | The pixel at the centre of each quarter has that quarter's colour. This needs real layout and paint. |
| embed | Report a token inside an iframe and a token inside a shadow root. | Both tokens match. |

## Why a pass means the work happened

- The site makes new random values for every run: the price, the release, the order number, the item, the
  code, the colours and the tokens. A tool cannot pass by returning a remembered answer.
- The site records every request. The form and dialog tasks pass only when the POST arrived with the right
  body. The runner reads that record from the site, not from the tool.
- The flow reads its answers only from the text the tool gives an agent as its page snapshot.
- `check.py` holds all pass rules. Adapters hold none.

## One flow for every tool

`adapters/common.py` holds the flow. Each adapter maps nine actions onto one tool: open, snapshot, click, fill,
select, check, wait for text, wait for load, and screenshot. An adapter finds elements the way an agent would
with that tool: through the references in the tool's snapshot, or through the tool's own role and label
locators. `adapters/README.md` is the contract.

A task that a tool cannot do is recorded with the tool's own error text, and the flow moves to the next task.

## Numbers

| Number | How it is taken |
| --- | --- |
| Tasks always passed | Tasks that passed in every checked run. Checked runs are separate from timed runs. |
| Full passes | Checked runs in which all seven tasks passed. |
| Warm flow | `hyperfine`, median wall time of one flow with the tool's session already running, after two warm-up flows. |
| Cold flow | `hyperfine`, median wall time of start, one flow, and stop. |
| Memory | Sum of proportional set size (Pss) over every process the tool left running, read from its systemd scope after the checked runs. |
| Bytes read per flow | Bytes of text the tool printed across all actions of one flow. This is what an agent's context receives. |
| Page read sizes | Bytes of each way the tool offers to read one page of 300 table rows. |
| Before the first action | Bytes an agent loads before it can act: the tool definitions of an MCP server, or the tool's own guide for agents. |
| Header for one site | A header is set for the site. The page then loads an image and fetches from a second origin. The site's record shows whether the header went there too. |

## Model-driven runs

`model_run.py` measures what the scripted flow cannot: what a model spends to do the same seven tasks with a tool.

- The model gets [model/TASKS.md](../model/TASKS.md): the seven tasks in plain words and the keys of the answers
  file. It gets the name of the tool and nothing about how the tool works.
- Each run is one headless Claude Code session with no user settings, no skills and no project instructions.
  A command-line tool is one command on the model's PATH, wired to a browser session the adapter started. An MCP
  server is attached as an MCP server, and the model then has no shell. A library is a `python` that has it installed.
- `check.py` scores the run the same way as a scripted flow: from the site's record and the answers file.
- Seconds are the wall time of the model's session. For a command-line tool the browser session is already running. For an MCP server, a library and e2e, the time includes starting the browser.
- Tokens, cost and model calls come from the session's own usage record. Input tokens count every token the
  model read across all its calls, cached or not. Cost is the list price the session reports.
- e2e brings its own agent, so its two model modes run through e2e, not through Claude Code. Its test file opens
  each task's first page and names the fields to extract. The model does the rest from the same task sentences.
- `model/judge.py` asks a decision model (TypeSafe Jev) whether the text the tool printed supports each answer,
  and whether the screenshot shows the page. Each run is judged a second time with another run's answers and a
  blank picture, which must fail. `check.py` still decides what passed.

## Limits

- One machine and one small site. The site has no third-party scripts, no login wall and no bot detection.
  A tool that passes here can still fail on a large application.
- Wall time includes each tool's own waiting rule after an action. A tool that waits a fixed time after every
  click is slower here and may be more reliable on a slow site. The site does not test that.
- A task that fails fast makes a flow shorter. Compare times only between tools with the same tasks passed.
- The scripted flow does not measure how well a model uses a tool. The model-driven runs do, for one model,
  one agent program and five runs per tool. Four tools ran at the same time, so their seconds include that load.
- In a model-driven run the model is told not to use another HTTP client. Each transcript is searched for one;
  nothing stops the model from using it.
- Chrome-based tools are pointed at one Chrome for Testing binary where the tool allows it. Each tool still
  chooses its own flags and window size.
- Memory is read once per tool with the last page open. It is not a peak.
