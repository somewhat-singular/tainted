# /// script
# requires-python = "==3.14.*"
# dependencies = []
# ///
"""Make a static copy of the viewer that any web host can serve. Use it through the Makefile.

uv run freeze.py examples   rank the sessions, write the two extremes to examples.json
uv run freeze.py build      write the static app to build/frozen
uv run freeze.py check      compare it with the sessions and try it in Google Chrome
"""
import json, re, shutil, subprocess, sys, tempfile, threading
from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import product
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "app"))
import server

DATA, EXAMPLES, OUT = HERE / "data/trace-commons", HERE / "examples.json", HERE / "build/frozen"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
EACH = 5  # sessions kept at each end
FIRST = "39082932"  # shown first: the JSX transpiler, the example in the article
WEBSITE = "https://somewhat-singular.github.io/"  # the frozen app is one folder below it
GROUPS = {"most": "Most tainted", "least": "Least tainted"}


def share(s):
    return (s["said"] + s["did"]) / s["chars"]


def sessions():
    """Register every session in the server under a short, stable id. Returns {id: stats}."""
    server.files.clear()
    server.files.update({p.name[:8]: p for p in sorted(DATA.glob("*.jsonl"))})
    if not server.files:
        sys.exit("No sessions. Run: make data")
    return {i: server.load(i).stats() for i in server.files}


def examples():
    ranked = sorted((stats := sessions()), key=lambda i: share(stats[i]))
    chosen = {"most": ranked[::-1][:EACH], "least": ranked[:EACH]}
    EXAMPLES.write_text(json.dumps(chosen, indent=2) + "\n")
    for group, ids in chosen.items():
        print(GROUPS[group])
        for i in ids:
            print(f"  {share(stats[i]):4.0%}  {i}  {server.load(i).title}")


def charts_for(ids):
    """Every chart the frozen page can ask for: (file name, query). Names must match url.chart() in app.js."""
    for kind, who, back, split in product(server.charts.TYPES, [*ids, "all"], (0, 1), (0, 1)):
        if (kind == "grid" and who == "all") or (kind == "made" and not back):
            continue
        whole = who == "all"
        q = {"type": kind, "scope": "set" if whole else "run", "back": back, "split": split} | ({"set": DATA.name} if whole else {"run": who})
        yield f"{kind}-{who}-{back}{split}.svg", {k: [str(v)] for k, v in q.items()}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    path.write_bytes(text.encode("utf-8", "replace"))


def card(run, start=2900, cols=32, rows=22, cell=10):
    """Picture for the app's card on the website: a real excerpt of the first session, 50 characters per square."""
    c = server.charts
    color = {c.SAFE: c.GREY, c.SAID: c.RED, c.DID: c.RED, c.BACK: c.PINK}
    squares = c.chunk_classes(run.mask, 50)[start:start + cols * rows]
    body = "".join(f'<rect x="{i % cols * cell}" y="{i // cols * cell}" width="{cell - 1.5}" height="{cell - 1.5}" fill="{color[k]}"/>' for i, k in enumerate(squares))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cols * cell - 1.5} {rows * cell - 1.5}">{body}</svg>'


def build():
    stats, chosen = sessions(), json.loads(EXAMPLES.read_text())
    ids = [i for g in GROUPS for i in chosen[g]]
    if missing := [i for i in ids if i not in stats]:
        sys.exit(f"In examples.json but not in the data: {missing}")
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(HERE / "app/static", OUT)
    shutil.copy(HERE / "LICENSE", OUT)
    page = (OUT / "index.html").read_text()
    page = page.replace('<html lang="en">', '<html lang="en" data-frozen>', 1).replace(f'href="{WEBSITE}', 'href="../')
    # Analytics belongs to the website, not to the viewer people run themselves: the script is in the website's repository.
    page = page.replace("</head>", '<script src="../analytics.js" defer></script>\n</head>', 1)
    page = page.replace("</footer>", '  <p><a href="../privacy.html">Privacy</a></p>\n</footer>', 1)
    write(OUT / "index.html", page)
    write(OUT / "card.svg", card(server.load(FIRST)))
    runs = [{"id": i, "title": server.load(i).title, "set": GROUPS[g], **stats[i]} for g in GROUPS for i in chosen[g]]
    write(OUT / "data/runs.json", {"runs": runs, "skipped": [], "total": len(stats), "first": FIRST})
    for i in ids:
        r = server.load(i)
        write(OUT / f"data/run/{i}.json", {"title": r.title, **stats[i], "source": server.source(i), "segs": r.segs})
    for name, q in charts_for(ids):
        write(OUT / "data/chart" / name, server.chart(q))
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"{len(ids)} sessions, {size / 1e6:.1f} MB in {OUT.relative_to(HERE)}")


# Runs in Chrome next to the page: opens every session with every option, then clicks a square.
TEST = """<!DOCTYPE html><iframe id="f" src="index.html" width="1200" height="900"></iframe><pre id="out">unfinished</pre><script>
const out = {runs: {}, errors: []}, f = document.getElementById("f"), wait = ms => new Promise(r => setTimeout(r, ms));
f.onload = async () => {
  try {
    const d = f.contentDocument, $ = id => d.getElementById(id), w = f.contentWindow;
    w.addEventListener("error", e => out.errors.push(e.message));
    const until = async (ok, what) => { for (let i = 0; i < 400; i++) { if (ok()) return; await wait(25); } throw new Error("timeout: " + what); };
    const idle = () => $("chart").querySelector("svg") && !$("chart").classList.contains("busy");
    await until(() => idle() && $("transcript").children.length, "first session");
    out.first = $("run").value;
    out.hidden = [...d.querySelectorAll(".live")].every(e => !e.getClientRects().length);
    for (const id of [...$("run").options].map(o => o.value)) {
      $("transcript").replaceChildren(); $("run").value = id; $("run").onchange();
      await until(() => idle() && $("transcript").children.length, id);
      out.runs[id] = {tainted: $("stats").querySelector("dd").textContent, characters: $("stats").querySelectorAll("dd")[3].textContent, charts: 0};
      for (const type of ["grid", "runs", "learned", "made"]) for (const scope of ["set", "run"]) for (const back of [true, false]) for (const split of [true, false]) {
        $("type").value = type; $("scope").value = scope; $("back").checked = back; $("split").checked = split;
        $("chart").replaceChildren(); $("type").onchange();
        await until(idle, [id, type, scope, back, split].join(" "));
        out.runs[id].charts++;
      }
      $("type").value = "grid"; $("type").onchange(); await until(() => idle() && $("chart").className === "grid", "grid");
      const s = $("chart").querySelector("svg"), m = s.getScreenCTM(), p = new w.DOMPoint(+s.dataset.x + 2, +s.dataset.top + 2).matrixTransform(m);
      $("chart").onclick({clientX: p.x, clientY: p.y});
      out.runs[id].click = !!$("transcript").querySelector(".here .at");
    }
    out.message = $("message").textContent;
  } catch (e) { out.errors.push(String(e)); }
  document.getElementById("out").textContent = JSON.stringify(out);
  document.title = "done";
};
</script>"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path != "/_test.html":
            return super().do_GET()
        body = TEST.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def in_chrome():
    web = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=OUT))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        dom = subprocess.run([CHROME, "--headless", f"--user-data-dir={d}", "--virtual-time-budget=600000", "--dump-dom",
                              f"http://127.0.0.1:{web.server_port}/_test.html"], check=True, capture_output=True, text=True, timeout=300).stdout
    web.shutdown()
    text = unescape(re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)[1])
    return json.loads(text) if text.startswith("{") else {"runs": {}, "errors": [text]}


def private_words():
    """This computer's user name and Git identity, read when the check runs so they are never written here."""
    git = lambda k: subprocess.run(["git", "config", "--global", k], capture_output=True, text=True).stdout.strip()
    words = {str(Path.home()), Path.home().name, git("user.email"), *git("user.name").split()}
    return [w.lower() for w in words if len(w) >= 4]


def check():
    stats, problems = sessions(), []
    chosen = json.loads(EXAMPLES.read_text())
    ids = [i for g in GROUPS for i in chosen[g]]
    listed = {r["id"]: r for r in json.loads((OUT / "data/runs.json").read_text())["runs"]}
    for i in ids:
        saved, segs = json.loads((OUT / f"data/run/{i}.json").read_text()), server.load(i).segs
        for where, s in ("list", listed.get(i, {})), ("session", saved):
            if any(s.get(k) != v for k, v in stats[i].items()):
                problems.append(f"{i}: the numbers in the {where} differ from the data")
        if [s["text"].encode("utf-8", "replace") for s in segs] != [s["text"].encode() for s in saved["segs"]]:
            problems.append(f"{i}: the transcript differs from the data")
    problems += [f"missing chart: {n}" for n, _ in charts_for(ids) if not (OUT / "data/chart" / n).is_file()]

    seen = in_chrome()
    problems += [f"page: {e}" for e in [*seen["errors"], seen.get("message")] if e]
    if not problems:
        if seen["first"] != FIRST or not seen["hidden"]:
            problems.append("page: wrong first session, or live-only controls are visible")
        for i in ids:
            r = seen["runs"].get(i, {})
            if r.get("characters") != f"{stats[i]['chars']:,}" or r.get("charts") != 32 or not r.get("click"):
                problems.append(f"page: {i} does not work: {r}")

    # Our own files only: sessions are published as they are in the public dataset.
    tracked = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=HERE, check=True, capture_output=True, text=True).stdout.split("\n")
    ours = [HERE / f for f in tracked if f and (HERE / f).is_file()] + [p for p in OUT.rglob("*") if p.is_file() and OUT / "data" not in p.parents]
    for p in ours:
        content = p.read_bytes().lower()
        problems += [f"private detail in {p.relative_to(HERE)}" for w in private_words() if w.encode() in content]
    if problems:
        sys.exit("\n".join(["FAILED", *dict.fromkeys(problems)]))
    print(f"OK: {len(ids)} sessions match the data, {sum(r['charts'] for r in seen['runs'].values())} chart views and {len(ids)} clicks work, no private detail in {len(ours)} files")


if __name__ == "__main__":
    commands = {"examples": examples, "build": build, "check": check}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
