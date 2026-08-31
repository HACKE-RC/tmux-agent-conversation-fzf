"""Shared session loading, filtering and sorting for tmux-agent-sessions."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from shutil import which

OPENCODE_PARTS = os.path.expanduser("~/.local/share/opencode/storage/part")
CHUNK = 400  # transcripts per ripgrep call, to stay under ARG_MAX

SORTS = ("recent", "oldest", "size", "title", "dir")
SORT_LABEL = {
    "recent": "newest first",
    "oldest": "oldest first",
    "size": "largest first",
    "title": "title a–z",
    "dir": "by directory",
}

DEFAULT_STATE = {"agents": [], "dirs": [], "sort": "recent", "match": "", "keys": {}}


def state_path() -> str:
    """Where remembered filters live between popups."""
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "tmux-agent-sessions", "state.json")


# ------------------------------------------------------------------ sessions

def sessions() -> list[dict]:
    try:
        out = subprocess.run(
            ["lc", "--json", "--all", "--limit", "0"],
            capture_output=True, text=True, check=True,
        ).stdout
    except FileNotFoundError:
        sys.exit("lc is not on PATH — install it with: uv tool install list-coding-agents")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"lc failed: {exc.stderr.strip() or exc}")
    return json.loads(out) if out.strip() else []


# --------------------------------------------------------------------- state

def load_state(path: str | None) -> dict:
    state = dict(DEFAULT_STATE)
    if path and os.path.exists(path):
        try:
            with open(path) as handle:
                state.update(json.load(handle))
        except (OSError, ValueError):
            pass
    if state.get("sort") not in SORTS:
        state["sort"] = "recent"
    return state


def save_state(path: str, state: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.{os.getpid()}"
    with open(tmp, "w") as handle:
        json.dump(state, handle)
    os.replace(tmp, path)


# ------------------------------------------------------------------ filtering

def grep_files(query: str, paths: list[str]) -> set[str]:
    """Paths whose contents contain query, via ripgrep or grep."""
    if which("rg"):
        base = ["rg", "-l", "--fixed-strings", "--ignore-case", "--no-messages",
                "--text", "--no-ignore", "--hidden", "-e", query]
    else:
        base = ["grep", "-rlFi", "-e", query]

    hits: set[str] = set()
    for start in range(0, len(paths), CHUNK):
        try:
            done = subprocess.run(base + paths[start:start + CHUNK],
                                  capture_output=True, text=True)
        except OSError:
            return hits
        hits.update(line for line in done.stdout.splitlines() if line)
    return hits


def opencode_hits(query: str) -> set[str]:
    """Session ids whose opencode message parts contain query.

    opencode keeps only metadata in the session file, so searching the listed
    transcript path would never match anything a person actually wrote.
    """
    if not os.path.isdir(OPENCODE_PARTS):
        return set()
    ids = set()
    for part in grep_files(query, [OPENCODE_PARTS]):
        try:
            with open(part) as handle:
                ids.add(json.load(handle).get("sessionID", ""))
        except (OSError, ValueError):
            continue
    ids.discard("")
    return ids


def under(cwd: str, folder: str) -> bool:
    cwd = os.path.realpath(cwd or "")
    return cwd == folder or cwd.startswith(folder + os.sep)


def apply_filters(rows: list[dict], state: dict) -> list[dict]:
    agents = set(state.get("agents") or [])
    if agents:
        rows = [r for r in rows if r.get("agent") in agents]

    folders = [os.path.realpath(os.path.expanduser(d)) for d in (state.get("dirs") or [])]
    if folders:
        rows = [r for r in rows if any(under(r.get("cwd", ""), f) for f in folders)]

    query = (state.get("match") or "").strip()
    if query:
        paths = [r["path"] for r in rows if r.get("path") and os.path.exists(r["path"])]
        matched = grep_files(query, paths)
        ids = opencode_hits(query)
        rows = [r for r in rows if r.get("path") in matched or r.get("id") in ids]
    return rows


def sort_rows(rows: list[dict], mode: str) -> list[dict]:
    if mode == "oldest":
        return sorted(rows, key=lambda r: r.get("updated", 0))
    if mode == "size":
        return sorted(rows, key=lambda r: -r.get("bytes", 0))
    if mode == "title":
        return sorted(rows, key=lambda r: clean(r.get("title") or r.get("id", "")).lower())
    if mode == "dir":
        return sorted(rows, key=lambda r: (r.get("cwd", ""), -r.get("updated", 0)))
    return sorted(rows, key=lambda r: -r.get("updated", 0))


# ----------------------------------------------------------------- formatting

def clean(text) -> str:
    return " ".join(str(text or "").split())


def shorten(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


def ellipsize(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def age(updated: float, now: float | None = None) -> str:
    secs = max(0, int((now or time.time()) - updated))
    if secs < 60:
        return f"{secs}s"
    for cutoff, div, unit in ((3600, 60, "m"), (86400, 3600, "h"), (604800, 86400, "d")):
        if secs < cutoff:
            return f"{secs // div}{unit}"
    return f"{secs // 604800}w"


def human(size: float) -> str:
    for unit in ("B", "K", "M", "G"):
        if size < 1024 or unit == "G":
            return f"{size:.0f}{unit}"
        size /= 1024
    return ""
