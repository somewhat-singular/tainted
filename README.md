# Tainted: trajectory viewer

See which parts of an AI agent session the model wrote, and export the charts.
Made for the article [Tainted](https://somewhatsingular.substack.com/p/tainted), on Somewhat Singular.

**[Try it in your browser](https://somewhat-singular.github.io/tainted/)**: 10 example sessions, nothing to install.

- **Tainted**: written by the model, its words and its tool calls.
- **Read back**: a line the model wrote earlier that returns in a tool result.
- **Safe**: the rest, such as human messages, files and command output.

![One session, square by square](figures/1-one-session.png)

## Run it

You need [uv](https://docs.astral.sh/uv/).

```
make data      # optional: download the example sessions (about 60 MB)
make run       # then open http://127.0.0.1:8765
```

To list your own sessions too: `uv run app/server.py data path/to/folder`.
It reads Claude Code and Pi `.jsonl` files and mini-swe-agent `.traj.json` files.
It listens on your machine only, and opened files stay in memory.

`make figures` rebuilds the figures (uses Google Chrome on macOS).

## How it is counted

Every character gets one label, using fixed rules and no AI:

- **Tainted**: model text, visible reasoning, tool calls, conversation summaries and subagent reports.
- **Read back**: a line of a tool result identical to one the model wrote earlier with a file tool, and that it had not been given before. Indentation and line numbers are ignored.
- **Safe**: everything else.

The rules are in `app/taint.py`. Known limits: lines under 20 characters, lines changed since, files written through a shell command and model text pasted by a person all count as safe. A line that is the same by coincidence counts as read back. Images, hidden reasoning and anything not recorded as a message are not counted.

## Build the static version

```
make examples  # choose the 5 most and 5 least tainted sessions again (rewrites examples.json)
make preview   # build it in build/frozen, then open http://127.0.0.1:8766
make check     # compare it with the data and try it in Google Chrome (macOS)
make site      # check it, then copy it to ../somewhat-singular.github.io/tainted
```

The static version has no server: transcripts and charts are saved in advance by `freeze.py`.
So it cannot open your own files, change the square size or set chart titles.

## Licences

- Code: MIT, see `LICENSE`. The Somewhat Singular name and logo are not covered.
- Page styles: Clarity, see `app/static/CLARITY-LICENSE.txt`.
- Poppins font: SIL Open Font License, see `app/static/fonts/Poppins-OFL.txt`.
- Charter font: Bitstream, see `app/static/fonts/Charter-LICENSE.txt`.
- Example sessions: Trace Commons, CC BY 4.0, see `data/trace-commons/SOURCE.md`. They are not in this repository; the static version includes 10 of them, converted to another format.
