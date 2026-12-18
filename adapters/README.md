# Adapters

One file per tool. An adapter is a driver class plus `common.main(make_driver)`. The shared flow in
`common.py` calls the driver; `check.py` decides what passed from the site's own record. Do not put task logic
or answers in an adapter.

## The driver

`make_driver(variant)` returns an object with these methods. Each returns the text the tool printed for that
action, exactly what an agent would have to read, or `""`.

| Method | Meaning |
|---|---|
| `start()` / `stop()` | Launch and close the tool's browser session. |
| `open(url)` | Load the URL. |
| `snapshot()` | The tool's default way to show an agent the page (accessibility tree, text, outline). |
| `click(role, name)` | Click the element with this ARIA role and accessible name, for example `("link", "Docs")`. |
| `fill(role, name, text)` | Replace the value of the text field with this label. |
| `select(name, option)` | Choose the option with this visible label in the `<select>` labelled `name`. |
| `check(role, name)` | Tick the checkbox or radio button with this role and name. |
| `wait_text(text)` | Return when the page shows this text. |
| `wait_loaded()` | Return when a page load started by the last click has finished. `""` if the tool already waits. |
| `screenshot(path)` | Save a PNG of the viewport at `path`. |
| `readers()` | Names of zero-argument methods that each read the current page a different way (default snapshot, interactive-only, text, outline). Used to compare how much an agent must read. |
| `set_header(base, name, value)` | Make the browser send this header to the site at `base` only. Return `False` if the tool has no such feature. |

Rules:

- Use the tool the way its own agent guide says. Find elements the way an agent would with that tool: through
  the references in its snapshot, or its own role or label locators. Use page JavaScript only when the tool's
  normal interface is a script.
- The flow reads answers only from `snapshot()` text. Do not add the answer to that text from another source.
- Point Chrome-based tools at `common.chrome()` when the tool takes a browser path. If it cannot, say which
  browser it ran.
- Run headless. Keep every file the tool writes under the adapter's working folder.
- `common.main(make_driver)` keeps the driver alive in a background process between `start` and `stop`. A tool
  that already keeps its own background process between commands passes `daemon=False`.

## Model-driven runs

`model_run.py` lets a model do the tasks with the tool. It needs one more method, `shell()`, which says how a model
reaches the session that `start()` made:

| Kind of tool | `shell()` returns |
| --- | --- |
| Command line | `{"name": "<command>", "argv": [...], "env": {...}, "cwd": "<folder>"}`. `argv` is the command with the flags that select the running session. `env` and `cwd` are optional, and so are `tail` (arguments added after the model's own) and `note` (one sentence of setup the model is told). |
| MCP server | `{"mcp": [<server command>, ...]}` |
| Library | `{"name": "python", "argv": [<interpreter with the library>], "session": false, "library": "<its name>", "note": "..."}` |

`model_run.py` puts a command with that name on the model's PATH. The model is told the command's name and that
`--help` shows its commands, and nothing about how the tool works.

## Check an adapter

```sh
python3 server.py --port 8931 &
./try.sh adapters/<tool>.py <variant> 5
```

Each line ends with seven digits, one per task in this order: read, navigate, form, wait, dialog, screenshot,
embed. `1` means the site's record confirms the task.
