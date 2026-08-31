#!/usr/bin/env python3
"""Emit one TSV row per coding-agent session, for the fzf picker.

Row layout: path, agent, id, cwd, title, query, display. fzf searches and shows
only the display field; the hidden ones are what the preview and open scripts
act on. Carrying the content query in the row is what lets the preview
highlight matches after fzf has cleared its own query.
"""
from __future__ import annotations

import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentlib as lib  # noqa: E402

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


def main() -> int:
    args = sys.argv[1:]
    state_path = None
    paths_only = False
    overrides: dict = {}

    while args:
        flag = args.pop(0)
        if flag == "--state":
            state_path = args.pop(0)
        elif flag == "--cwd":
            overrides["dirs"] = [args.pop(0)]
        elif flag == "--match":
            overrides["match"] = args.pop(0)
        elif flag == "--agent":
            overrides.setdefault("agents", []).append(args.pop(0))
        elif flag == "--sort":
            overrides["sort"] = args.pop(0)
        elif flag == "--paths-only":
            paths_only = True
        else:
            sys.exit(f"unknown argument: {flag}")

    state = lib.load_state(state_path)
    state.update(overrides)

    rows = lib.sort_rows(lib.apply_filters(lib.sessions(), state), state["sort"])

    if paths_only:
        sys.stdout.write("".join(r["path"] + "\n" for r in rows if r.get("path")))
        return 0

    now = time.time()
    query = lib.clean(state.get("match", ""))
    agent_w = max((len(r.get("agent", "")) for r in rows), default=6)
    show_size = state["sort"] == "size"

    out = []
    for r in rows:
        agent = r.get("agent", "?")
        title = lib.clean(r.get("title") or r.get("name") or r.get("id", ""))
        stamp = lib.human(r.get("bytes", 0)) if show_size else lib.age(r.get("updated", now), now)
        display = (
            f"{AGENT_COLOR.get(agent, DIM)}{agent:<{agent_w}}{RESET} "
            f"{DIM}{stamp:>5}{RESET}  "
            f"{lib.ellipsize(title, TITLE_WIDTH):<{TITLE_WIDTH}}  "
            f"{DIM}{lib.shorten(r.get('cwd', ''))}{RESET}"
        )
        out.append("\t".join((
            r.get("path", ""), agent, r.get("id", ""), r.get("cwd", ""),
            title or r.get("id", ""), query, display,
        )))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
