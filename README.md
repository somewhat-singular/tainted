# Tainted: trajectory viewer

See which parts of an AI agent session the model wrote, and export the charts.
Made for [Somewhat Singular](https://somewhatsingular.substack.com/).

![One session, square by square](figures/1-one-session.png)

## Run it

You need [uv](https://docs.astral.sh/uv/).

```
sh data/fetch_data.sh      # optional: download the example sessions (about 60 MB)
uv run app/server.py       # then open http://127.0.0.1:8765
```

To list your own sessions too: `uv run app/server.py data path/to/folder`.
It reads Claude Code and Pi `.jsonl` files and mini-swe-agent `.traj.json` files.
It listens on your machine only, and opened files stay in memory.

`uv run make_figures.py` rebuilds the figures (uses Google Chrome on macOS). Counting rules are in `app/taint.py`.

## Licences

- Code: MIT, see `LICENSE`.
- Page styles: Clarity, see `app/static/CLARITY-LICENSE.txt`.
- Poppins font: SIL Open Font License, see `app/static/fonts/Poppins-OFL.txt`.
- Charter font: Bitstream, see `app/static/fonts/Charter-LICENSE.txt`.
- Example sessions: Trace Commons, CC BY 4.0, see `data/trace-commons/SOURCE.md`. They are not in this repository.
