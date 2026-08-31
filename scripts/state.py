#!/usr/bin/env python3
"""Read and mutate the picker's filter/sort state, and render its menus.

The picker keeps its state in a JSON file whose path is baked into the fzf key
bindings, so every binding mutates the same settings and reloads from them.
"""
from __future__ import annotations

import os
import signal
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentlib as lib  # noqa: E402

signal.signal(signal.SIGPIPE, signal.SIG_DFL)

DIM = "\033[38;5;245m"
ON = "\033[38;5;114m"
ACCENT = "\033[38;5;209m"
RESET = "\033[0m"
ALL = "__all__"


def counts(field: str) -> list[tuple[str, int, float]]:
    """(value, session count, newest timestamp) for an agent or cwd field."""
    tally: dict[str, list] = {}
    for row in lib.sessions():
        key = row.get(field) or "?"
        entry = tally.setdefault(key, [0, 0.0])
        entry[0] += 1
        entry[1] = max(entry[1], row.get("updated", 0))
    return [(value, n, seen) for value, (n, seen) in tally.items()]


def menu(state: dict, kind: str) -> None:
    field = "agent" if kind == "agents" else "cwd"
    chosen = set(state.get(kind) or [])
    rows = counts(field)
    rows.sort(key=lambda r: -r[2] if kind == "dirs" else -r[1])

    width = max((len(lib.shorten(r[0])) for r in rows), default=8)
    width = min(width, 60)
    print(f"{ALL}\t{DIM}  everything ({sum(r[1] for r in rows)} sessions){RESET}")
    for value, n, _ in rows:
        mark = f"{ON}●{RESET}" if value in chosen else f"{DIM}○{RESET}"
        label = lib.ellipsize(lib.shorten(value), width)
        print(f"{value}\t{mark} {label:<{width}}  {DIM}{n}{RESET}")


def header(state: dict) -> None:
    """Top line: what the list is currently showing."""
    bits = [f"{DIM}sort{RESET} {lib.SORT_LABEL[state['sort']]}"]
    if state.get("agents"):
        bits.append(f"{DIM}agent{RESET} {ACCENT}{'+'.join(state['agents'])}{RESET}")
    if state.get("dirs"):
        shown = ", ".join(lib.shorten(d) for d in state["dirs"][:2])
        extra = f" +{len(state['dirs']) - 2}" if len(state["dirs"]) > 2 else ""
        bits.append(f"{DIM}dir{RESET} {ACCENT}{shown}{extra}{RESET}")
    if state.get("match"):
        bits.append(f"{DIM}content{RESET} {ACCENT}{state['match']}{RESET}")
    print("   ".join(bits))


def brief(key: str) -> str:
    """ctrl-f -> ^f, alt-x -> M-x; anything else is left alone."""
    if key.startswith("ctrl-") and len(key) == 6:
        return "^" + key[5]
    if key.startswith("alt-") and len(key) == 5:
        return "M-" + key[4]
    return key


def footer(state: dict, width: int) -> None:
    """Bottom bar: the key hints, laid out on an even grid."""
    keys = state.get("keys") or {}
    hints = [
        ("enter", "reopen"),
        (brief(keys.get("search", "ctrl-f")), "content"),
        (brief(keys.get("agent", "ctrl-a")), "agent"),
        (brief(keys.get("dir", "ctrl-d")), "dir"),
        (brief(keys.get("sort", "ctrl-s")), "sort"),
        (brief(keys.get("here", "ctrl-t")), "here"),
        (brief(keys.get("reset", "ctrl-r")), "clear"),
        (brief(keys.get("pager", "ctrl-o")), "transcript"),
    ]
    gap = 3
    cell = max(len(f"{key} {label}") for key, label in hints)
    columns = min(max(1, (width + gap) // (cell + gap)), len(hints))
    rows = -(-len(hints) // columns)
    columns = -(-len(hints) // rows)  # even the rows out rather than orphan one

    for row in range(rows):
        line = []
        for column in range(columns):
            index = row * columns + column
            if index >= len(hints):
                break
            key, label = hints[index]
            # pad the whole cell so every column starts at the same offset
            pad = "" if index == len(hints) - 1 else " " * (cell - len(key) - 1 - len(label))
            line.append(f"{ACCENT}{key}{RESET} {DIM}{label}{RESET}{pad}")
        print((" " * gap).join(line).rstrip())


def main() -> int:
    if len(sys.argv) < 3:
        return 0
    command, path, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    state = lib.load_state(path)

    if command == "init":
        state = dict(lib.DEFAULT_STATE)
        state["keys"] = dict(pair.split("=", 1) for pair in rest if "=" in pair)
    elif command == "reopen":
        # keep remembered filters, refresh the key hints, and drop the content
        # query: reviving it would make every popup pay a full ripgrep pass
        # before it could draw.
        state["keys"] = dict(pair.split("=", 1) for pair in rest if "=" in pair)
        state["match"] = ""
    elif command == "path":
        print(lib.state_path())
        return 0
    elif command == "reset":
        keys = state.get("keys", {})
        state = dict(lib.DEFAULT_STATE)
        state["keys"] = keys
    elif command == "cycle-sort":
        order = lib.SORTS
        state["sort"] = order[(order.index(state["sort"]) + 1) % len(order)]
    elif command == "set-sort":
        state["sort"] = rest[0] if rest and rest[0] in lib.SORTS else state["sort"]
    elif command == "set-match":
        state["match"] = " ".join(rest).strip()
    elif command in ("set-agents", "set-dirs"):
        field = "agents" if command == "set-agents" else "dirs"
        values = [v for v in rest if v]
        state[field] = [] if ALL in values else values
    elif command in ("menu-agents", "menu-dirs"):
        menu(state, "agents" if command == "menu-agents" else "dirs")
        return 0
    elif command == "header":
        header(state)
        return 0
    elif command == "footer":
        footer(state, int(rest[0]) if rest and rest[0].isdigit() else 100)
        return 0
    elif command == "get":
        print(state.get(rest[0], "") if rest else "")
        return 0
    else:
        sys.exit(f"unknown command: {command}")

    lib.save_state(path, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
