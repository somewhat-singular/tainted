"""Draw the charts as standalone SVG. Used by the app and by make_figures.py."""
import base64, math
from collections import Counter
from html import escape
from types import SimpleNamespace as Layout
from pathlib import Path
from taint import SAFE, SAID, DID, BACK

BG, INK, MUTED = "#fcfcfb", "#353535", "#666667"
GREY, RED, AMBER, PINK = "#d3d2cc", "#c9302c", "#e39a00", "#eba39d"
# Two layouts: large type for article images, standard type sizes for the page. cols = squares per row in the session grid.
ARTICLE = Layout(W=1000, M=40, cols=200, title=32, sub=18, legend=16, text=18, small=15, value=17, wrap=(50, 92), top=58, lead=(40, 26),
                 bars=380, axis=58, band=62, step=130, row=46, bar=32, left=290)
SCREEN = Layout(W=1120, M=20, cols=180, title=16, sub=14, legend=12, text=14, small=12, value=14, wrap=(110, 140), top=30, lead=(22, 20),
                bars=220, axis=44, band=28, step=76, row=28, bar=18, left=220)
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


def _layout(o):
    return SCREEN if o.get("screen") else ARTICLE


def _frame(title, subtitle, o, body, height, attrs="", legend=True):
    L = _layout(o)
    W, M, out, y = L.W, L.M, [], L.top
    for l in _wrap(title, L.wrap[0]):
        out.append(_t(M, y, l, L.title, 600)); y += L.lead[0]
    for l in _wrap(subtitle, L.wrap[1]):
        out.append(_t(M, y - 4, l, L.sub, fill=MUTED)); y += L.lead[1]
    if legend:
        items = [(GREY, "Safe")] + ([(AMBER, "Model's words"), (RED, "Model's tool calls")] if o["split"]
                                    else [(RED, "Tainted: written by the model")])
        if o["back"]:
            items.append((PINK, "Read back: its own text in a tool result"))
        x = M
        for c, s in items:
            k = L.legend
            out += [_r(x, y, k, k, c), _t(x + k * 1.5, y + k * .875, s, k, fill=MUTED)]; x += k * 3.125 + len(s) * k * .55625
        y += L.legend + 6
    y += 18 if L is ARTICLE else 10
    H = y + height + (34 if L is ARTICLE else 18)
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
    L = _layout(o)
    M, n, w = L.M, len(cs), L.W - 2 * L.M
    cols = L.cols  # same square size for every session, so sessions compare by height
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
    L = _layout(o)
    W, M, h, left = L.W, L.M, L.bars, L.M + L.axis
    step = (W - M - left) / len(rows); gap = min(3, step * .2)
    body = ""
    for v in (0, .25, .5, .75, 1):
        body += _t(left - 12, h * (1 - v) + 6, f"{v:.0%}", L.small, fill=MUTED, anchor="end")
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
    L = _layout(o)
    W, M, w, y, body = L.W, L.M, L.W - 2 * L.M, 0, ""
    bad = s["said"] + s["did"]
    for label, parts, n, note in (
            ("Everything in the transcript", _parts(s, o), s["chars"], f"{pct(bad, s['chars'])} tainted"),
            ("What standard fine-tuning learns to write", [p for p in _parts(s, o) if p[0] not in ("Safe", "Read back")], bad, "100% tainted")):
        body += _t(M, y + L.text, label, L.text) + _t(W - M, y + L.text, note, L.text, weight=600, anchor="end")
        x = M
        for name, v, c in parts:
            dw = w * v / n if n else 0
            body += _r(x, y + L.text + 14 if L is ARTICLE else y + 24, dw - (3 if x + dw < W - M - 1 else 0), L.band, c, f"{name}: {pct(v, n)}"); x += dw
        y += L.step
    return _frame(o["title"] or "Some of the text, all of the lesson", o["subtitle"] or "Share of characters", o, body, y - (34 if L is ARTICLE else 20))


def made(made_of, o, top=7):
    tot = sum(made_of.values())
    items = Counter(made_of).most_common()
    if len(items) > top + 1:
        items = items[:top] + [("Everything else", sum(v for _, v in items[top:]))]
    L = _layout(o)
    W, M, left, big, body = L.W, L.M, L.left, max(v for _, v in items), ""
    words = {"Model text", "Reasoning", "Conversation summary", "Subagent report"}
    for i, (k, v) in enumerate(items):
        y, dw = i * L.row, (W - M - left - 80) * v / big
        body += _t(left - 14, y + L.bar * .5 + 6, k, L.value, anchor="end") + _r(left, y, dw, L.bar, AMBER if o["split"] and k in words else RED, f"{k}: {v:,} characters")
        body += _t(left + dw + 10, y + L.bar * .5 + 6, f"{v / tot:.0%}" if v / tot >= .005 else "<1%", L.value, 600)
    return _frame(o["title"] or "What the tainted text is made of", o["subtitle"] or f"Share of the {tot:,} characters the model wrote",
                  o, body, len(items) * L.row - (L.row - L.bar), legend=False)
