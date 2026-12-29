"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const pct = (a, b) => b ? Math.round(100 * a / b) + "%" : "0%";
const num = n => n.toLocaleString("en-US");
const SHORT = 700;
const FROZEN = "frozen" in document.documentElement.dataset; // static copy made by freeze.py: same page, saved answers
let runs = [], run = null, marked = null, chartFailed = false, sort = { key: "taint", down: true }, chartNo = 0, runNo = 0;

async function api(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "The server did not answer");
  return r;
}
const say = e => { $("message").textContent = e ? e.message || e : ""; };
const current = () => runs.find(r => r.id === $("run").value);

function params() {
  const r = current();
  return new URLSearchParams({ run: r.id, set: r.set, type: $("type").value, scope: $("scope").value, chunk: $("chunk").value,
    back: $("back").checked ? 1 : 0, split: $("split").checked ? 1 : 0, title: $("title").value, subtitle: $("subtitle").value });
}

const flag = id => $(id).checked ? 1 : 0;
const taint = r => (r.said + r.did) / r.chars;
const url = {
  runs: () => FROZEN ? "data/runs.json" : "/api/runs",
  run: id => FROZEN ? `data/run/${id}.json` : "/api/run?id=" + encodeURIComponent(id),
  chart: () => { // file names must match chart_name() in freeze.py
    if (!FROZEN) return "/chart.svg?" + params();
    const type = $("type").value, whole = type !== "grid" && $("scope").value === "set";
    return `data/chart/${type}-${whole ? "all" : current().id}-${type === "made" ? 1 : flag("back")}${flag("split")}.svg`;
  },
};

async function draw() {
  if (!current()) return;
  const no = ++chartNo, type = $("type").value;
  $("chunkBox").hidden = $("hint").hidden = type !== "grid";
  $("scopeBox").hidden = type === "grid";
  $("backBox").hidden = type === "made";
  for (const id of ["chunkBox", "scopeBox", "backBox"]) $(id).style.display = $(id).hidden ? "none" : "";
  $("transcript").classList.toggle("split", $("split").checked);
  $("chart").classList.add("busy");
  try {
    const svg = await (await api(url.chart())).text();
    if (no !== chartNo) return;
    $("chart").replaceChildren(document.importNode(new DOMParser().parseFromString(svg, "image/svg+xml").documentElement, true));
    $("chart").className = type;
    if (chartFailed) { say(""); chartFailed = false; }
  } catch (e) { if (no === chartNo) { say(e); chartFailed = true; } } finally { if (no === chartNo) $("chart").classList.remove("busy"); }
}

async function select(id) {
  $("run").value = id;
  const no = ++runNo;
  $("tip").hidden = true;
  draw(); table();
  try {
    const next = await (await api(url.run(id))).json();
    if (no !== runNo) return;
    run = next;
    const bad = run.said + run.did;
    $("stats").replaceChildren(...[["Tainted", pct(bad, run.chars)], ["Read back", pct(run.back, run.chars)], ["Safe", pct(run.safe, run.chars)],
      ["Characters", num(run.chars)], ["Tool calls", num(run.calls)], ["Empty reasoning blocks", `${num(run.reasoning_empty)} of ${num(run.reasoning)}`], ["Model", run.model]]
      .map(([k, v]) => { const d = el("div"); d.append(el("dt", k), el("dd", v)); return d; }));
    const s = run.source || {}, link = (href, text, dl) => { const a = el("a", text); a.href = href; if (dl) a.download = ""; else { a.target = "_blank"; a.rel = "noopener"; } return a; };
    $("links").replaceChildren(...[s.dataset && link(s.dataset, `Dataset: ${s.dataset_name}`), s.file && link(s.file, "This session on the dataset site"),
      !FROZEN && link("/raw?id=" + encodeURIComponent(id), "Download the raw file", true)].filter(Boolean));
    transcript();
  } catch (e) { if (no === runNo) say(e); }
}

function body(seg, from, to, at) {
  const pre = el("pre"), cuts = new Set([from, to]);
  for (const [a, b] of seg.back) for (const x of [a, b]) if (x > from && x < to) cuts.add(x);
  if (at) for (const x of at) if (x > from && x < to) cuts.add(x);
  const list = [...cuts].sort((a, b) => a - b);
  for (let i = 0; i < list.length - 1; i++) {
    const [a, b] = [list[i], list[i + 1]], s = seg.chars.slice(a, b).join("");
    const here = at && a >= at[0] && b <= at[1], echoed = seg.back.some(([x, y]) => a >= x && b <= y);
    pre.append(here ? el("span", s, "at") : echoed ? el("mark", s) : s);
  }
  return pre;
}

function fill(box, seg, at) {
  seg.chars ||= Array.from(seg.text); // Python counts code points, not UTF-16 units
  const n = seg.chars.length, long = n > SHORT;
  let from = 0, to = n;
  if (long && !box.open) { from = at ? Math.max(0, at[0] - 300) : 0; to = Math.min(n, from + SHORT); }
  box.replaceChildren(el("b", `${seg.label} · ${num(n)} characters`));
  if (from) box.append(el("pre", "…"));
  box.append(body(seg, from, to, at));
  if (long) {
    const b = el("button", box.open ? "Show less" : "Show all");
    b.type = "button"; b.onclick = () => { box.open = !box.open; fill(box, seg, at); };
    box.append(b);
  }
}

function transcript() {
  const f = $("filter").value;
  const keep = run.segs.filter(s => f === "all" || (f === "bad" ? s.cls > 0 : f === "back" ? s.back.length : s.cls === 0));
  $("count").textContent = `${num(keep.length)} of ${num(run.segs.length)} parts`;
  $("transcript").replaceChildren(...keep.map(s => { const d = el("div", null, "seg c" + s.cls); s.box = d; fill(d, s); return d; }));
  if (!keep.length) $("transcript").append(el("p", "Nothing to show with this filter."));
  $("transcript").scrollTop = 0;
}

function spot(ev) { // which characters are under the pointer
  const svg = $("chart").querySelector("svg");
  if (!svg || $("type").value !== "grid" || !run) return null;
  const d = svg.dataset, p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
  const col = Math.floor((p.x - d.x) / d.cell), row = Math.floor((p.y - d.top) / d.cell), i = row * d.cols + col;
  if (col < 0 || col >= +d.cols || row < 0 || i >= +d.n) return null;
  const a = i * d.chunk, b = Math.min(run.chars, a + +d.chunk);
  let lo = 0, hi = run.segs.length - 1;
  while (lo < hi) { const m = (lo + hi + 1) >> 1; run.segs[m].start <= a ? lo = m : hi = m - 1; }
  return { a, b, seg: run.segs[lo] };
}

$("chart").onmousemove = ev => {
  const s = spot(ev), text = s ? `${s.seg.label}, characters ${num(s.a + 1)} to ${num(s.b)}` : ev.target.dataset?.tip;
  $("tip").hidden = !text;
  if (!text) return;
  $("tip").textContent = text;
  $("tip").style.left = Math.min(ev.clientX + 14, innerWidth - $("tip").offsetWidth - 8) + "px";
  $("tip").style.top = Math.min(ev.clientY + 14, innerHeight - $("tip").offsetHeight - 8) + "px";
};
$("chart").onmouseleave = () => { $("tip").hidden = true; };
$("chart").onclick = ev => {
  const s = spot(ev);
  if (!s) return;
  if ($("filter").value !== "all") { $("filter").value = "all"; transcript(); }
  if (marked?.box.isConnected) { marked.box.classList.remove("here"); fill(marked.box, marked); }
  marked = s.seg;
  s.seg.box.open = false;
  fill(s.seg.box, s.seg, [s.a - s.seg.start, s.b - s.seg.start]);
  s.seg.box.classList.add("here");
  $("transcript").scrollIntoView({ block: "center" });
  const target = s.seg.box.querySelector(".at") || s.seg.box;
  $("transcript").scrollTop += target.getBoundingClientRect().top - $("transcript").getBoundingClientRect().top - 80;
};

const COLS = [["title", "Session", r => r.title], ["taint", "Tainted", taint], ["back", "Read back", r => r.back / r.chars],
  ["chars", "Characters", r => r.chars], ["calls", "Tool calls", r => r.calls], ["model", "Model", r => r.model]];
function table() {
  $("table").tHead.replaceChildren(el("tr"));
  for (const [key, label] of COLS) {
    const th = el("th"), b = el("button", label + (sort.key === key ? (sort.down ? " ↓" : " ↑") : ""));
    b.onclick = () => { sort = { key, down: sort.key === key ? !sort.down : key !== "title" }; table(); };
    th.append(b); $("table").tHead.rows[0].append(th);
  }
  const get = COLS.find(c => c[0] === sort.key)[2];
  const rows = [...runs].sort((a, b) => { const x = get(a), y = get(b); return (x < y ? -1 : x > y ? 1 : 0) * (sort.down ? -1 : 1); });
  $("table").tBodies[0].replaceChildren(...rows.map(r => {
    const tr = el("tr", null, r.id === $("run").value ? "on" : ""), b = el("button", r.title), first = el("td");
    b.onclick = () => { select(r.id); scrollTo({ top: 0 }); };
    first.append(b);
    tr.append(first, ...[pct(r.said + r.did, r.chars), pct(r.back, r.chars), num(r.chars), num(r.calls), r.model].map(v => el("td", v)));
    return tr;
  }));
}

async function list(pick) {
  const data = await (await api(url.runs())).json();
  runs = data.runs;
  const groups = Map.groupBy ? Map.groupBy(runs, r => r.set) : runs.reduce((m, r) => m.set(r.set, [...(m.get(r.set) || []), r]), new Map());
  $("run").replaceChildren(...[...groups].map(([name, rs]) => { const g = el("optgroup"); g.label = name; g.append(...rs.map(r => { const o = el("option", `${Math.round(100 * taint(r))}% tainted · ${r.title}`); o.value = r.id; return o; })); return g; }));
  if (data.total) $("scope").options[0].textContent = `All ${data.total} sessions`;
  if (runs.length) await select([pick, data.first].find(id => runs.some(r => r.id === id)) || runs[0].id);
  if (!runs.length) say("No sessions found. Open a file, or start the server with a folder.");
  else if (data.skipped.length) say(`${data.skipped.length} files could not be read. First one: ${data.skipped[0]}`);
}

async function openFiles(fs) {
  say("");
  let last, failed = [];
  for (const f of fs) {
    try { last = (await (await api("/api/open?name=" + encodeURIComponent(f.name), { method: "POST", headers: { "X-Viewer": "1" }, body: f })).json()).id; }
    catch (e) { failed.push(`${f.name}: ${e.message}`); }
  }
  if (last) await list(last);
  if (failed.length) say(failed.join(" "));
}

function save(blob, ext) {
  const a = el("a"), name = $("type").value === "grid" || $("scope").value === "run" ? current().title : FROZEN ? "all-sessions" : current().set;
  a.href = URL.createObjectURL(blob);
  a.download = `${$("type").value}-${name.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 50)}.${ext}`;
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function exportChart(png) {
  try {
    const blob = new Blob([await (await api(url.chart())).text()], { type: "image/svg+xml" });
    if (!png) return save(blob, "svg");
    const img = new Image(), src = URL.createObjectURL(blob);
    await new Promise((ok, no) => { img.onload = ok; img.onerror = () => no(new Error("The chart could not be converted")); img.src = src; });
    const c = el("canvas"); c.width = img.width * 2; c.height = img.height * 2;
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    URL.revokeObjectURL(src);
    c.toBlob(b => save(b, "png"), "image/png");
  } catch (e) { say(e); }
}

const step = d => { const o = [...$("run").options], i = o.findIndex(x => x.value === $("run").value); if (o.length) select(o[(i + d + o.length) % o.length].value); };
$("prev").onclick = () => step(-1);
$("next").onclick = () => step(1);
$("run").onchange = () => select($("run").value);
$("filter").onchange = transcript;
for (const id of ["type", "scope", "chunk", "back", "split"]) $(id).onchange = draw;
let wait; for (const id of ["title", "subtitle"]) $(id).oninput = () => { clearTimeout(wait); wait = setTimeout(draw, 250); };
$("png").onclick = () => exportChart(true);
$("svg").onclick = () => exportChart(false);
$("file").onchange = async () => { await openFiles($("file").files); $("file").value = ""; };
addEventListener("dragover", e => e.preventDefault());
addEventListener("drop", e => { e.preventDefault(); if (!FROZEN) openFiles(e.dataTransfer.files); });
list(new URLSearchParams(location.search).get("run")).catch(say);
