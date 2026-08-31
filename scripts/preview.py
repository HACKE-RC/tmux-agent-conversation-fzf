#!/usr/bin/env python3
"""Render a readable excerpt of a coding-agent session for the fzf preview pane.

Usage: preview.py <transcript-path> <agent> <session-id> [content-query]

Every agent stores transcripts differently, so extraction is per-agent with a
generic JSON fallback. Only the head and tail of a transcript are read, which
keeps the preview responsive on the multi-hundred-megabyte ones.
"""
from __future__ import annotations

import json
import os
import re
import signal
import sys
import time

signal.signal(signal.SIGPIPE, signal.SIG_DFL)

BOLD = "\033[1m"
DIM = "\033[38;5;245m"
USER = "\033[38;5;209m"
AGENT = "\033[38;5;75m"
HIT = "\033[38;5;226m\033[1m"
RESET = "\033[0m"

TAIL_BYTES = 256 * 1024
HEAD_LINES = 400
KEEP = 8            # messages shown from the tail
WRAP = 4            # lines shown per message
OPENCODE = os.path.expanduser("~/.local/share/opencode/storage")

# Harnesses inject context into the user turn. None of it is what you typed, so
# it makes a useless preview and a misleading "opening prompt".
INJECTED = re.compile(
    r"<(system-reminder|INSTRUCTIONS|command-name|command-message|local-command-[\w-]+|"
    r"user-memory-input|environment_details|env)>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
BOILERPLATE = (
    "# agents.md", "# claudemd", "caveat: the messages below",
    "<environment", "this session is being continued", "you are ", "# memory",
)


def spoken(text: str) -> str:
    """The part of a user turn a human actually wrote, or '' if none of it is."""
    stripped = INJECTED.sub("", text or "").strip()
    lowered = stripped.lower()
    if not stripped or any(lowered.startswith(mark) for mark in BOILERPLATE):
        return ""
    return stripped


def head_lines(path: str, count: int) -> list[str]:
    out = []
    with open(path, "rb") as handle:
        for line in handle:
            out.append(line.decode("utf-8", "replace"))
            if len(out) >= count:
                break
    return out


def tail_lines(path: str, limit: int = TAIL_BYTES) -> list[str]:
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        handle.seek(max(0, size - limit))
        blob = handle.read().decode("utf-8", "replace")
    lines = blob.splitlines()
    return lines[1:] if size > limit and lines else lines


def text_of(content) -> str:
    """Pull the human-readable text out of a message content field."""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if content.get("type") in ("tool_use", "tool_result", "thinking"):
            return ""
        for key in ("text", "content"):
            if key in content:
                return text_of(content[key])
        return ""
    if isinstance(content, list):
        return "\n".join(filter(None, (text_of(part) for part in content)))
    return ""


def from_claude(obj):
    if obj.get("type") in ("user", "assistant") and isinstance(obj.get("message"), dict):
        return obj["type"], text_of(obj["message"].get("content"))
    return None


def from_codex(obj):
    payload = obj.get("payload")
    if obj.get("type") == "response_item" and isinstance(payload, dict) \
            and payload.get("type") == "message" and payload.get("role") in ("user", "assistant"):
        return payload["role"], text_of(payload.get("content"))
    return None


def from_droid(obj):
    message = obj.get("message")
    if obj.get("type") == "message" and isinstance(message, dict) \
            and message.get("role") in ("user", "assistant"):
        return message["role"], text_of(message.get("content"))
    return None


def generic(obj):
    for holder in (obj, obj.get("payload"), obj.get("message")):
        if isinstance(holder, dict) and holder.get("role") in ("user", "assistant"):
            body = text_of(holder.get("content", holder.get("text", "")))
            if body:
                return holder["role"], body
    return None


EXTRACT = {"claude": from_claude, "codex": from_codex, "droid": from_droid}


def jsonl_messages(path: str, agent: str) -> tuple[list, list]:
    """Return (head messages, tail messages) as (role, text) pairs."""
    pick = EXTRACT.get(agent, generic)

    def scan(lines):
        found = []
        for line in lines:
            line = line.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            got = pick(obj) or generic(obj)
            if got and got[1].strip():
                found.append(got)
        return found

    return scan(head_lines(path, HEAD_LINES)), scan(tail_lines(path))


def opencode_messages(session_id: str) -> tuple[list, list]:
    """opencode keeps roles under storage/message and text under storage/part."""
    folder = os.path.join(OPENCODE, "message", session_id)
    if not os.path.isdir(folder):
        return [], []
    records = []
    for name in os.listdir(folder):
        try:
            with open(os.path.join(folder, name)) as handle:
                meta = json.load(handle)
        except (OSError, ValueError):
            continue
        parts = []
        part_dir = os.path.join(OPENCODE, "part", meta.get("id", ""))
        if os.path.isdir(part_dir):
            for part_name in sorted(os.listdir(part_dir)):
                try:
                    with open(os.path.join(part_dir, part_name)) as handle:
                        part = json.load(handle)
                except (OSError, ValueError):
                    continue
                if part.get("type") == "text" and part.get("text"):
                    parts.append(part["text"])
        if parts:
            records.append((meta.get("time", {}).get("created", 0),
                            meta.get("role", "?"), "\n".join(parts)))
    records.sort(key=lambda r: r[0])
    pairs = [(role, body) for _, role, body in records]
    return pairs, pairs


def age(seconds: float) -> str:
    secs = max(0, int(time.time() - seconds))
    for cutoff, div, unit in ((60, 1, "s"), (3600, 60, "m"), (86400, 3600, "h"), (604800, 86400, "d")):
        if secs < cutoff:
            return f"{secs // div}{unit} ago"
    return f"{secs // 604800}w ago"


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return ""


def show(role: str, body: str, query: str = "") -> None:
    colour = USER if role == "user" else AGENT
    label = "you" if role == "user" else "agent"
    lines = [ln for ln in body.strip().splitlines() if ln.strip()]
    if query:
        lines = [ln for ln in lines if query.lower() in ln.lower()] or lines[:1]
    print(f"{colour}{label}{RESET} {DIM}·{RESET} ", end="")
    for i, line in enumerate(lines[:WRAP]):
        line = line[:400]
        if query:
            line = re.sub(re.escape(query), lambda m: f"{HIT}{m.group(0)}{RESET}",
                          line, flags=re.IGNORECASE)
        print(line if i == 0 else f"      {line}")
    if len(lines) > WRAP:
        print(f"      {DIM}… {len(lines) - WRAP} more lines{RESET}")
    print()


def main() -> int:
    if len(sys.argv) < 4:
        return 0
    path, agent, session_id = sys.argv[1], sys.argv[2], sys.argv[3]
    query = sys.argv[4] if len(sys.argv) > 4 else ""

    if not os.path.exists(path):
        print(f"{DIM}transcript is gone: {path}{RESET}")
        return 0

    stat = os.stat(path)
    print(f"{BOLD}{agent}{RESET} {DIM}·{RESET} {age(stat.st_mtime)} "
          f"{DIM}·{RESET} {human(stat.st_size if os.path.isfile(path) else 0)}")
    print(f"{DIM}{path}{RESET}\n")

    try:
        if agent == "opencode":
            first, last = opencode_messages(session_id)
        elif os.path.isfile(path):
            first, last = jsonl_messages(path, agent)
        else:
            first, last = [], []
    except OSError as exc:
        print(f"{DIM}could not read transcript: {exc}{RESET}")
        return 0

    if not first and not last:
        print(f"{DIM}no readable messages in this store{RESET}")
        return 0

    if query:
        seen, pool = set(), []
        for message in first + last:
            if id(message) not in seen:
                seen.add(id(message))
                pool.append(message)
        hits = [m for m in pool if query.lower() in m[1].lower()]
        if hits:
            print(f"{DIM}matches for {RESET}{HIT}{query}{RESET}\n")
            for role, body in hits[:KEEP]:
                show(role, body, query)
            return 0
        # only the head and tail of a transcript are read, so a match in a long
        # conversation's middle is real but not shown here
        print(f"{DIM}{HIT}{query}{RESET}{DIM} matched deeper in this transcript "
              f"than the preview reads{RESET}\n")

    opening = next(((role, spoken(body)) for role, body in first
                    if role == "user" and spoken(body)), None)
    if opening:
        print(f"{DIM}── opening prompt ──{RESET}")
        show(*opening)

    recent = []
    for role, body in last:
        body = spoken(body) if role == "user" else body.strip()
        if body and (role, body) != opening:
            recent.append((role, body))
    if recent[-KEEP:]:
        print(f"{DIM}── latest ──{RESET}")
        for role, body in recent[-KEEP:]:
            show(role, body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
