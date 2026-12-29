"""Read agent trajectories and mark every character as safe, tainted or read back.

Supported: Claude Code .jsonl, Pi .jsonl, mini-swe-agent .traj.json.

SAID  the model's text, including conversation summaries and subagent reports
DID   the model's tool calls: name and inputs
BACK  a line in a tool result that the model itself wrote earlier in the session
SAFE  everything else: human messages, files, command output
Not counted: images, encrypted reasoning, and context the harness logs outside messages.
"""
import json, re
from collections import Counter
from dataclasses import dataclass, field

SAFE, SAID, DID, BACK = 0, 1, 2, 3
SUBAGENTS = {"Agent", "Task"}
WRITTEN = {"content", "new_string", "newText", "new_str", "new_source"}
MIN_LINE = 20  # shorter lines are too common to attribute


@dataclass
class Run:
    title: str = ""
    models: Counter = field(default_factory=Counter)
    segs: list = field(default_factory=list)   # {label, cls, start, text, back: [[a, b], ...]}
    mask: bytearray = field(default_factory=bytearray)
    made_of: Counter = field(default_factory=Counter)  # label -> tainted characters
    calls: int = 0
    reasoning: int = 0
    reasoning_empty: int = 0

    def stats(self):
        n = [self.mask.count(c) for c in range(4)]
        return {"chars": len(self.mask), "safe": n[SAFE], "said": n[SAID], "did": n[DID], "back": n[BACK],
                "calls": self.calls, "reasoning": self.reasoning, "reasoning_empty": self.reasoning_empty,
                "model": ", ".join(m for m, _ in self.models.most_common(2)) or "not recorded"}


def _text(x):
    if isinstance(x, str):
        return x
    if isinstance(x, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in x)
    return "" if x is None else json.dumps(x, ensure_ascii=False)


def _bare(line):
    return re.sub(r"^\s*\d+(\t|→|:|-)", "", line).strip()


class _Builder:
    def __init__(self):
        self.run, self.given, self.wrote, self.tool = Run(), set(), set(), {}

    def add(self, label, cls, text):
        if not text:
            return
        r, start, back = self.run, len(self.run.mask), []
        r.mask += bytes([cls]) * len(text)
        if cls == SAFE:
            pos = 0
            for line in text.splitlines(keepends=True):
                bare = _bare(line)
                if len(bare) >= MIN_LINE:
                    if label.startswith("Result") and bare in self.wrote:
                        r.mask[start + pos:start + pos + len(line)] = bytes([BACK]) * len(line)
                        if back and back[-1][1] == pos:
                            back[-1][1] += len(line)
                        else:
                            back.append([pos, pos + len(line)])
                    else:
                        self.given.add(bare)
                pos += len(line)
        else:
            r.made_of[label] += len(text)
        r.segs.append({"label": label, "cls": cls, "start": start, "text": text, "back": back})

    def call(self, id_, name, args):
        self.run.calls += 1
        self.tool[id_] = name
        self.add(f"Tool call: {name}", DID, f"{name} {_text(args)}")
        self._remember(args)

    def _remember(self, x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in WRITTEN and isinstance(v, str):
                    self.wrote |= {b for l in v.splitlines() if len(b := l.strip()) >= MIN_LINE and b not in self.given}
                else:
                    self._remember(v)
        elif isinstance(x, list):
            for v in x:
                self._remember(v)

    def result(self, id_, content, name=None):
        name = name or self.tool.get(id_, "tool")
        if name in SUBAGENTS:
            self.add("Subagent report", SAID, _text(content))
        else:
            self.add(f"Result: {name}", SAFE, _text(content))

    def reason(self, text):
        self.run.reasoning += 1
        if (text or "").strip():
            self.add("Reasoning", SAID, text)
        else:
            self.run.reasoning_empty += 1

    def blocks(self, role, content, user_label="User message", user_cls=SAFE):
        for b in [{"type": "text", "text": content}] if isinstance(content, str) else content or []:
            t = b.get("type")
            if t == "text":
                self.add("Model text" if role == "assistant" else user_label,
                         SAID if role == "assistant" else user_cls, b.get("text", ""))
            elif t == "thinking":
                self.reason(b.get("thinking"))
            elif t in ("tool_use", "toolCall"):
                self.call(b.get("id"), b.get("name", "tool"), b.get("input", b.get("arguments")))
            elif t == "tool_result":
                self.result(b.get("tool_use_id"), b.get("content"))


def parse(data: bytes, name: str) -> Run:
    b, text = _Builder(), data.decode("utf-8", "replace")
    b.run.title = name
    try:
        whole = json.loads(text)
    except ValueError:
        whole = None
    if isinstance(whole, dict) and isinstance(whole.get("messages"), list):  # mini-swe-agent
        b.run.title = whole.get("info", {}).get("trial_id") or name
        for m in whole["messages"]:
            extra = m.get("extra") or {}
            if m["role"] == "system":
                b.add("System prompt", SAFE, _text(m.get("content")))
                b.add("Tool definitions", SAFE, _text(extra.get("tools")))
            else:
                b.blocks(m["role"], extra.get("blocks") or m.get("content"))
        return _check(b.run)
    for line in text.split("\n"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("aiTitle"):
            b.run.title = e["aiTitle"]
        if e.get("type") in ("compaction", "branch_summary"):  # Pi
            b.add("Conversation summary", SAID, _text(e.get("summary")))
        m = e.get("message")
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if m.get("model") and m["model"] != "<synthetic>":
            b.run.models[m["model"]] += 1
        if role == "toolResult":
            b.result(m.get("toolCallId"), m.get("content"), m.get("toolName"))
        elif role == "bashExecution":
            b.add("Result: user shell", SAFE, _text(m.get("output")))
        elif e.get("isCompactSummary"):
            b.blocks(role, m.get("content"), "Conversation summary", SAID)
        else:
            b.blocks(role, m.get("content"))
    return _check(b.run)


def _check(run):
    if not run.mask:
        raise ValueError("No messages found. Supported: Claude Code and Pi .jsonl, mini-swe-agent .traj.json.")
    return run


def total(stats):
    keys = ("chars", "safe", "said", "did", "back", "calls", "reasoning", "reasoning_empty")
    return {k: sum(s[k] for s in stats) for k in keys}
