# /// script
# requires-python = "==3.14.*"
# dependencies = []
# ///
"""Local trajectory viewer. Run: uv run app/server.py [folder ...] [--port 8765]

Every .jsonl or .traj.json below the folders is listed. Default folder: data/.
Nothing leaves this machine: it listens on 127.0.0.1 only, and opened files stay in memory.
"""
import argparse, hashlib, json, sys
from collections import Counter
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).parent))
import charts, taint

HERE = Path(__file__).parent
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain"}
MAX_UPLOAD = 200_000_000
files, opened, raw = {}, {}, {}


def scan(folders):
    files.clear()
    for folder in folders:
        for p in sorted([*folder.rglob("*.jsonl"), *folder.rglob("*.traj.json")]):
            files[hashlib.sha256(str(p).encode()).hexdigest()[:12]] = p


def source(id_):
    """Links for a session: source.json in its folder may give the dataset page and a file URL pattern."""
    if id_ not in files:
        return {}
    f = files[id_].parent / "source.json"
    try:
        s = json.loads(f.read_text())
    except (OSError, ValueError):
        return {}
    out = {"dataset": s.get("dataset", ""), "dataset_name": s.get("name", "Dataset")}
    if s.get("file"):
        out["file"] = s["file"].replace("{name}", files[id_].name)
    return {k: v for k, v in out.items() if v.startswith("https://") or k == "dataset_name"}


@lru_cache(maxsize=600)
def _load(path, mtime):
    return taint.parse(path.read_bytes(), path.name)


def load(id_):
    return opened[id_] if id_ in opened else _load(files[id_], files[id_].stat().st_mtime_ns)


def listing():
    out, skipped = [], []
    for id_ in [*opened, *files]:
        try:
            run = load(id_)
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as e:
            skipped.append(f"{files[id_].name}: {e}")
            continue
        out.append({"id": id_, "title": run.title, "set": files[id_].parent.name if id_ in files else "Opened files", **run.stats()})
    return {"runs": out, "skipped": skipped}


def chart(q):
    get = lambda k, d="": q.get(k, [d])[0]
    o = {"chunk": min(5000, max(10, int(get("chunk", "50")))), "back": get("back", "1") == "1", "split": get("split") == "1",
         "screen": True, "title": get("title")[:200], "subtitle": get("subtitle")[:300]}
    kind, scope = get("type", "grid"), get("scope", "run")
    if kind not in charts.TYPES:
        raise ValueError("Unknown chart type")
    if kind == "grid":
        return charts.grid(load(get("run")), o)
    if scope == "run":
        chosen = [load(get("run"))]
    else:
        ids = [r["id"] for r in listing()["runs"] if r["set"] == get("set")]
        chosen = [load(i) for i in ids]
    if not chosen:
        raise ValueError("No sessions in this set")
    if kind == "runs":
        return charts.runs([(r.title, r.stats()) for r in chosen], o)
    if kind == "learned":
        return charts.learned(taint.total([r.stats() for r in chosen]), o)
    return charts.made(sum((r.made_of for r in chosen), Counter()), o)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, mime="application/json"):
        body = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode("utf-8", "replace")
        self.send_response(code)
        for k, v in {"Content-Type": mime, "Content-Length": len(body), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:"}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def local(self):  # refuse other websites reaching this server through the browser
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def guard(self, fn):
        if not self.local():
            return self.send(403, {"error": "Local access only"})
        try:
            fn()
        except KeyError:
            self.send(404, {"error": "Session not found"})
        except (ValueError, OSError, TypeError, AttributeError) as e:
            self.send(400, {"error": str(e)})

    def do_GET(self):
        self.guard(self.get)

    def do_POST(self):
        self.guard(self.post)

    def get(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/api/runs":
            return self.send(200, listing())
        if u.path == "/api/run":
            r = load(q["id"][0])
            return self.send(200, {"title": r.title, **r.stats(), "source": source(q["id"][0]), "segs": r.segs})
        if u.path == "/raw":
            id_ = q["id"][0]
            data = raw[id_] if id_ in raw else files[id_].read_bytes()
            name = files[id_].name if id_ in files else "opened-file.jsonl"
            self.send_response(200)
            for k, v in {"Content-Type": "application/octet-stream", "Content-Length": len(data), "X-Content-Type-Options": "nosniff",
                         "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}.items():
                self.send_header(k, str(v))
            self.end_headers()
            return self.wfile.write(data)
        if u.path == "/chart.svg":
            return self.send(200, chart(q), "image/svg+xml")
        root = (HERE / "static").resolve()
        p = (root / (unquote(u.path).lstrip("/") or "index.html")).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            return self.send(404, {"error": "Not found"})
        self.send(200, p.read_bytes(), MIME.get(p.suffix, "application/octet-stream"))

    def post(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        if u.path != "/api/open" or self.headers.get("X-Viewer") != "1":
            return self.send(403, {"error": "Not allowed"})
        if n > MAX_UPLOAD:
            return self.send(413, {"error": "File is over 200 MB"})
        data = self.rfile.read(n)
        id_ = "o" + hashlib.sha256(data).hexdigest()[:12]
        opened[id_] = taint.parse(data, parse_qs(u.query).get("name", ["Opened file"])[0])
        raw[id_] = data
        self.send(200, {"id": id_})


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("folders", nargs="*", type=Path, default=[HERE.parent / "data"])
    a.add_argument("--port", type=int, default=8765)
    a = a.parse_args()
    for f in a.folders:
        if not f.is_dir():
            sys.exit(f"Not a folder: {f}")
    scan([f.resolve() for f in a.folders])
    print(f"{len(files)} files. Open http://127.0.0.1:{a.port}  (Ctrl+C to stop)", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
