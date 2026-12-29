# /// script
# requires-python = "==3.14.*"
# dependencies = []
# ///
"""Rebuild the article figures. Run: uv run make_figures.py  (PNG export uses Google Chrome)"""
import re, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "app"))
import charts, taint

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
EXAMPLE = "09d9abe9"  # close to the median tainted share, and small enough to draw
JSX = "39082932"  # "Build JSX transpiler in C++ with Makefile", the example in the Substack version
o = {"chunk": 50, "back": True, "split": False, "title": "", "subtitle": ""}

runs = {p.name[:8]: taint.parse(p.read_bytes(), p.name) for p in sorted((HERE / "data/trace-commons").glob("*.jsonl"))}
stats = [r.stats() for r in runs.values()]
t = taint.total(stats)
print(len(runs), "sessions", t)
print({k: f"{t[k] / t['chars']:.1%}" for k in ("safe", "said", "did", "back")})

figures = {
    "1-one-session": charts.grid(runs[EXAMPLE], o),
    "2-all-sessions": charts.runs([(r.title, r.stats()) for r in runs.values()], o),
    "3-read-vs-learned": charts.learned(t, o | {"title": "Half of the text, all of the lesson", "subtitle": f"Share of characters, {len(runs)} sessions"}),
    "5-jsx-session": charts.grid(runs[JSX], o | {"title": "A JSX transpiler in C++, 50 characters per square"}),
    "4-made-of": charts.made(sum((r.made_of for r in runs.values()), Counter()), o),
}
(HERE / "figures").mkdir(exist_ok=True)
for name, svg in figures.items():
    w, h = re.search(r'width="(\d+)" height="(\d+)"', svg).groups()
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "f.html"
        page.write_text(f"<!DOCTYPE html><meta charset=utf-8><style>body{{margin:0}}svg{{display:block}}</style>{svg}")
        subprocess.run([CHROME, "--headless", "--hide-scrollbars", "--force-device-scale-factor=2", f"--window-size={w},{h}", f"--user-data-dir={d}/p",
                        "--virtual-time-budget=2000", f"--screenshot={HERE / 'figures' / (name + '.png')}", page.as_uri()], check=True, capture_output=True, timeout=90)
    print(name, w, h)
