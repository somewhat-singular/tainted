"""Draw the charts as standalone SVG. Used by the app and by make_figures.py."""
import base64, math
from collections import Counter
from html import escape
from pathlib import Path
from taint import SAFE, SAID, DID, BACK

BG, INK, MUTED = "#fcfcfb", "#353535", "#666667"
GREY, RED, AMBER, PINK = "#d3d2cc", "#c9302c", "#e39a00", "#eba39d"
W, M = 1000, 40
COLS = 200  # squares per row in the session grid
FONT = Path(__file__).parent / "static/fonts"
TYPES = {"grid": "One run, square by square", "runs": "Tainted share, run by run",
         "learned": "What is read, what is learned", "made": "What the tainted text is made of"}


def _style():
    faces = "".join(f"@font-face{{font-family:Poppins;font-weight:{w};src:url(data:font/woff2;base64,"
                    f"{base64.b64encode((FONT / f'poppins-{w}.woff2').read_bytes()).decode()})}}" for w in (400, 600))
    return f"<style>{faces}text{{font-family:Poppins,sans-serif;fill:{INK}}}</style>"


def _t(x, y, s, size=18, weight=400, fill=INK, anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" style="fill:{fill};font-weight:{weight};text-anchor:{anchor}">{escape(s)}</text>'


def _r(x, y, w, h, c, tip=""):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(w, 0):.2f}" height="{h:.2f}" fill="{c}"' + (f' data-tip="{escape(tip)}"' if tip else "") + "/>"


def _wrap(s, n):
    lines = [""]
    for w in s.split():
        if lines[-1] and len(lines[-1]) + len(w) + 1 > n:
            lines.append("")
        lines[-1] = f"{lines[-1]} {w}".strip()
    return lines


def _colors(o):
    c = {SAFE: GREY, SAID: RED, DID: RED, BACK: PINK if o["back"] else GREY}
    if o["split"]:
        c[SAID] = AMBER
    return c


def _frame(title, subtitle, o, body, height, attrs="", legend=True):
    out, y = [], 58
    for l in _wrap(title, 50):
        out.append(_t(M, y, l, 32, 600)); y += 40
    for l in _wrap(subtitle, 92):
        out.append(_t(M, y - 4, l, 18, fill=MUTED)); y += 26
    if legend:
        items = [(GREY, "Safe")] + ([(AMBER, "Model's words"), (RED, "Model's tool calls")] if o["split"]
                                    else [(RED, "Tainted: written by the model")])
        if o["back"]:
            items.append((PINK, "Read back: its own text in a tool result"))
        x = M
        for c, s in items:
            out += [_r(x, y, 16, 16, c), _t(x + 24, y + 14, s, 16, fill=MUTED)]; x += 50 + len(s) * 8.9
        y += 22
    y += 18
    H = y + height + 34
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}" role="img" '
            f'aria-label="{escape(title)}. {escape(subtitle)}" data-top="{y}" {attrs}>{_style()}'
            f'<rect width="{W}" height="{H:.0f}" fill="{BG}"/>{"".join(out)}<g transform="translate(0 {y})">{body}</g></svg>')


def pct(a, b):
    return f"{a / b:.0%}" if b else "0%"


def chunk_classes(mask, size):
    """A chunk is tainted as soon as one character is; read back if it only holds read-back text."""
    out = bytearray()
    for i in range(0, len(mask), size):
        c = mask[i:i + size]
        d, s = c.count(DID), c.count(SAID)
        out.append((DID if d >= s else SAID) if d or s else BACK if BACK in c else SAFE)
    return out


def grid(run, o):
    cs, col = chunk_classes(run.mask, o["chunk"]), _colors(o)
    n, w = len(cs), W - 2 * M
    cols = COLS  # same square size for every session, so sessions compare by height
    cell, rows = w / cols, math.ceil(n / cols)
    gap = cell * .14
    paths = {}
    for i, c in enumerate(cs):
        paths.setdefault(col[c], []).append(
            f"M{M + i % cols * cell:.2f} {i // cols * cell:.2f}h{cell - gap:.2f}v{cell - gap:.2f}h-{cell - gap:.2f}z")
    body = "".join(f'<path d="{"".join(p)}" fill="{c}"/>' for c, p in paths.items())
    bad, back = sum(c in (SAID, DID) for c in cs), cs.count(BACK)
    sub = f"{n:,} squares in reading order: {pct(bad, n)} tainted" + (f", {pct(back, n)} read back" if o["back"] else "")
    return _frame(o["title"] or f"One agent session, {o['chunk']} characters per square", o["subtitle"] or sub, o, body, rows * cell,
                  f'data-cols="{cols}" data-cell="{cell}" data-x="{M}" data-chunk="{o["chunk"]}" data-n="{n}"')


def _parts(s, o):
    col = _colors(o)
    p = [("Model's words", s["said"], col[SAID]), ("Model's tool calls", s["did"], col[DID])] if o["split"] else \
        [("Tainted", s["said"] + s["did"], RED)]
    if o["back"]:
        p.append(("Read back", s["back"], PINK))
    return p + [("Safe", s["chars"] - sum(v for _, v, _ in p), GREY)]


def runs(rows, o):
    """rows: [(title, stats)]"""
    rows = sorted(rows, key=lambda r: (r[1]["said"] + r[1]["did"]) / r[1]["chars"])
    h, left = 380, M + 58
    step = (W - M - left) / len(rows); gap = min(3, step * .2)
    body = ""
    for v in (0, .25, .5, .75, 1):
        body += _t(left - 12, h * (1 - v) + 6, f"{v:.0%}", 15, fill=MUTED, anchor="end")
    for i, (name, s) in enumerate(rows):
        y = h
        for label, v, c in _parts(s, o):
            dh = h * v / s["chars"]; y -= dh
            body += _r(left + i * step, y, step - gap, dh, c, f"{name}: {label} {pct(v, s['chars'])}")
    shares = [(s["said"] + s["did"]) / s["chars"] for _, s in rows]
    k = len(shares); med = (shares[k // 2] + shares[(k - 1) // 2]) / 2
    return _frame(o["title"] or ("How much of each session the model wrote" if k > 1 else "How much of this session the model wrote"),
                  o["subtitle"] or (f"One bar per session, {k} sessions. Median {med:.0%}, from {min(shares):.0%} to {max(shares):.0%}" if k > 1
                                    else f"{med:.0%} of the characters"), o, body, h + 8)


def learned(s, o):
    w, y, body = W - 2 * M, 0, ""
    bad = s["said"] + s["did"]
    for label, parts, n, note in (
            ("Everything in the transcript", _parts(s, o), s["chars"], f"{pct(bad, s['chars'])} tainted"),
            ("What standard fine-tuning learns to write", [p for p in _parts(s, o) if p[0] not in ("Safe", "Read back")], bad, "100% tainted")):
        body += _t(M, y + 18, label) + _t(W - M, y + 18, note, weight=600, anchor="end")
        x = M
        for name, v, c in parts:
            dw = w * v / n if n else 0
            body += _r(x, y + 32, dw - (3 if x + dw < W - M - 1 else 0), 62, c, f"{name}: {pct(v, n)}"); x += dw
        y += 130
    return _frame(o["title"] or "Some of the text, all of the lesson", o["subtitle"] or "Share of characters", o, body, y - 34)


def made(made_of, o, top=7):
    tot = sum(made_of.values())
    items = Counter(made_of).most_common()
    if len(items) > top + 1:
        items = items[:top] + [("Everything else", sum(v for _, v in items[top:]))]
    left, big, body = 290, max(v for _, v in items), ""
    words = {"Model text", "Reasoning", "Conversation summary", "Subagent report"}
    for i, (k, v) in enumerate(items):
        y, dw = i * 46, (W - M - left - 80) * v / big
        body += _t(left - 14, y + 22, k, 17, anchor="end") + _r(left, y, dw, 32, AMBER if o["split"] and k in words else RED, f"{k}: {v:,} characters")
        body += _t(left + dw + 10, y + 22, f"{v / tot:.0%}" if v / tot >= .005 else "<1%", 17, 600)
    return _frame(o["title"] or "What the tainted text is made of", o["subtitle"] or f"Share of the {tot:,} characters the model wrote",
                  o, body, len(items) * 46 - 14, legend=False)
