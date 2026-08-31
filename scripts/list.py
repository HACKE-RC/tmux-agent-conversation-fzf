#!/usr/bin/env python3
"""Emit one TSV row per coding-agent session, for the fzf picker.

Row layout: path, agent, id, cwd, title, query, display. fzf searches and shows
only the display field; the hidden ones are what the preview and open scripts
act on. Carrying the content query in the row is what lets the preview
highlight matches after fzf has cleared its own query.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from shutil import which

# the picker pipes us into head/fzf, which close the pipe early
signal.signal(signal.SIGPIPE, signal.SIG_DFL)

AGENT_COLOR = {
    "claude": "\033[38;5;209m",
    "codex": "\033[38;5;75m",
    "opencode": "\033[38;5;114m",
    "droid": "\033[38;5;176m",
    "cursor": "\033[38;5;180m",
    "copilot": "\033[38;5;110m",
    "gemini": "\033[38;5;146m",
    "grok": "\033[38;5;145m",
    "kimi": "\033[38;5;150m",
}
DIM = "\033[38;5;245m"
RESET = "\033[0m"

TITLE_WIDTH = 44
OPENCODE_PARTS = os.path.expanduser("~/.local/share/opencode/storage/part")
CHUNK = 400  # transcripts per ripgrep call, to stay under ARG_MAX


def grep_files(query: str, paths: list[str]) -> set[str]:
    """Paths whose contents contain query, via ripgrep or grep."""
    tool = "rg" if which("rg") else "grep"
    if tool == "rg":
        base = ["rg", "-l", "--fixed-strings", "--ignore-case", "--no-messages",
                "--text", "--no-ignore", "--hidden", "-e", query]
    else:
        base = ["grep", "-rlFi", "-e", query]

    hits: set[str] = set()
    for start in range(0, len(paths), CHUNK):
        batch = paths[start:start + CHUNK]
        try:
            done = subprocess.run(base + batch, capture_output=True, text=True)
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
    found = grep_files(query, [OPENCODE_PARTS])
    ids = set()
    for part in found:
        try:
            with open(part) as handle:
                ids.add(json.load(handle).get("sessionID", ""))
        except (OSError, ValueError):
            continue
    ids.discard("")
    return ids


def content_filter(rows: list[dict], query: str) -> list[dict]:
    paths = [r["path"] for r in rows if r.get("path") and os.path.exists(r["path"])]
    matched = grep_files(query, paths)
    ids = opencode_hits(query)
    return [r for r in rows if r.get("path") in matched or r.get("id") in ids]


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


def age(updated: float, now: float) -> str:
    secs = max(0, int(now - updated))
    if secs < 60:
        return f"{secs}s"
    for cutoff, div, unit in ((3600, 60, "m"), (86400, 3600, "h"), (604800, 86400, "d")):
        if secs < cutoff:
            return f"{secs // div}{unit}"
    return f"{secs // 604800}w"


def clean(text: str) -> str:
    return " ".join(str(text or "").split())


def shorten(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


def ellipsize(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def main() -> int:
    args = sys.argv[1:]
    only_cwd = None
    paths_only = False
    keep = None
    match = None

    while args:
        flag = args.pop(0)
        if flag == "--cwd":
            only_cwd = os.path.realpath(args.pop(0))
        elif flag == "--paths-only":
            paths_only = True
        elif flag == "--match":
            match = args.pop(0)
        elif flag == "--keep":
            # a file of transcript paths to restrict the listing to
            with open(args.pop(0)) as handle:
                keep = {line.strip() for line in handle if line.strip()}
        else:
            sys.exit(f"unknown argument: {flag}")

    rows = sessions()
    if only_cwd:
        rows = [r for r in rows if os.path.realpath(r.get("cwd", "")) == only_cwd
                or os.path.realpath(r.get("cwd", "")).startswith(only_cwd + os.sep)]
    if keep is not None:
        rows = [r for r in rows if r.get("path") in keep]
    if match:
        rows = content_filter(rows, match)

    if paths_only:
        sys.stdout.write("".join(r["path"] + "\n" for r in rows if r.get("path")))
        return 0

    now = time.time()
    agent_w = max((len(r.get("agent", "")) for r in rows), default=6)
    out = []
    for r in rows:
        agent = r.get("agent", "?")
        title = clean(r.get("title") or r.get("name") or r.get("id", ""))
        color = AGENT_COLOR.get(agent, DIM)
        display = (
            f"{color}{agent:<{agent_w}}{RESET} "
            f"{DIM}{age(r.get('updated', now), now):>4}{RESET}  "
            f"{ellipsize(title, TITLE_WIDTH):<{TITLE_WIDTH}}  "
            f"{DIM}{shorten(r.get('cwd', ''))}{RESET}"
        )
        out.append("\t".join((
            r.get("path", ""), agent, r.get("id", ""), r.get("cwd", ""),
            title or r.get("id", ""), clean(match or ""), display,
        )))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
