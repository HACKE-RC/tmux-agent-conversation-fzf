# tmux-agent-sessions

`prefix + a` opens a fuzzy picker of every coding-agent session on this machine
— Claude Code, Codex, opencode, Droid, Cursor, Copilot, Gemini, Grok, Kimi —
and reopens the one you choose in a new tmux window, in that session's original
working directory.

Titles are searched as you type. `ctrl-f` searches the *contents* of every
transcript instead, so you can find the session where you discussed a thing
without remembering what it was called. Filters for agent and directory, and
five sort orders, compose on top of that.

```
┌ agent sessions ───────────────────────────────────────────────────────────┐
│ content ❯                                    │ claude · 2m ago · 808KB    │
│ sort largest first   agent codex   content … │                            │
│ claude   2m  tmux-plugin-a0     ~/tmux-plugin │ matches for catppuccin     │
│ codex    2d  Allow resizing…    ~/projects/lc │                            │
│ codex    3d  fix                ~/projects/lc │ you · the catppuccin theme │
│ claude   4d  find me session…   ~             │ agent · Reading the config │
│                                     35/35     │                            │
│ ──────────────────────────────────────────── │                            │
│ enter reopen    ^f content      ^a agent     │                            │
│ ^d dir          ^s sort         ^t here      │                            │
└───────────────────────────────────────────────────────────────────────────┘
```

What the list is showing sits at the top, under the prompt. The key hints sit
at the bottom behind a rule, laid out on an even grid that reflows to the width
of the list column — so they line up instead of running off the edge.

## Requires

[`lc`](https://github.com/HACKE-RC/lc) for session discovery, plus `fzf`.
Ripgrep is used for content search when present, `grep` otherwise.

```sh
uv tool install list-coding-agents
```

## Install

With [tpm](https://github.com/tmux-plugins/tpm), from a local checkout:

```tmux
run-shell '~/tmux-agent-sessions/agent_sessions.tmux'
```

Then reload: `prefix + r`.

## Keys

Inside the picker:

| Key | Result |
| --- | --- |
| `enter` | Reopen the session in a new window |
| `ctrl-f` | Search transcript *contents* for what you typed |
| `ctrl-a` | Filter by agent, from a menu with session counts |
| `ctrl-d` | Filter by directory, from a searchable menu |
| `ctrl-s` | Cycle the sort order |
| `ctrl-t` | Limit the list to the current pane's directory |
| `ctrl-r` | Clear every filter and go back to all sessions |
| `ctrl-o` | Open the raw transcript in a pager instead of resuming |
| `esc` | Close without opening anything |

Typing filters on agent, title, and directory. `ctrl-f` reruns the search over
transcript bodies and keeps the query alive in the preview, which highlights
where each session matched.

## Filtering and sorting

Every filter composes — agent, directory and content search apply together, and
the header shows what is currently active:

```
sort largest first   agent codex+claude   dir ~/projects/lc   content catppuccin
```

`ctrl-a` and `ctrl-d` open a menu listing what actually exists in your session
store, each with a count. `tab` marks several, `enter` applies, `esc` keeps
what you had. The first entry, *everything*, clears that filter.

The directory menu is searchable, so a project with a long path is a few
keystrokes away; it lists directories newest-session-first.

`ctrl-s` cycles the sort order:

| Order | Meaning |
| --- | --- |
| `recent` | Last opened, newest first (default) |
| `oldest` | Last opened, oldest first |
| `size` | Largest transcript first — the column switches to show sizes |
| `title` | Title, A–Z |
| `dir` | Grouped by directory, newest first inside each |

### What is remembered

Your agent filter, directory filter and sort order persist between popups and
across restarts, kept in:

```text
$XDG_STATE_HOME/tmux-agent-sessions/state.json   (~/.local/state/… by default)
```

Close the picker with the list narrowed to `codex` in `~/projects/lc`, sorted
largest-first, and that is how it opens next time. `ctrl-r` clears the filters,
and that sticks too.

The **content search does not persist**. Reviving it would make every popup
rerun a full ripgrep pass — seconds of delay — before it could draw a single
row, so `ctrl-f` is a one-shot query each time the picker opens.

`@agent-sessions-remember off` makes everything ephemeral instead, as it was
before. `@agent-sessions-scope` and `@agent-sessions-sort` seed a *fresh* state
file, so they apply on first run and whenever the state file is missing —
after that, what you last chose wins.

## Options

| Option | Default | What it does |
| --- | --- | --- |
| `@agent-sessions-key` | `a` | Key bound in the prefix table |
| `@agent-sessions-scope` | `all` | Scope for a fresh state file: `all`, or `dir` for the current directory |
| `@agent-sessions-sort` | `recent` | Sort for a fresh state file: `recent`, `oldest`, `size`, `title`, `dir` |
| `@agent-sessions-remember` | `on` | Keep filters and sort between popups; `off` forgets them on close |
| `@agent-sessions-reuse` | `on` | Jump to an existing window for a session instead of resuming twice |
| `@agent-sessions-search-key` | `ctrl-f` | Content search |
| `@agent-sessions-agent-key` | `ctrl-a` | Agent filter menu |
| `@agent-sessions-dir-key` | `ctrl-d` | Directory filter menu |
| `@agent-sessions-sort-key` | `ctrl-s` | Cycle sort order |
| `@agent-sessions-reset-key` | `ctrl-r` | Reset to all sessions |
| `@agent-sessions-here-key` | `ctrl-t` | Limit to the current directory |
| `@agent-sessions-pager-key` | `ctrl-o` | Open the transcript in a pager |
| `@agent-sessions-preview-width` | `55` | Preview pane width, as a percent of the popup |
| `@agent-sessions-popup-width` | `90%` | Popup width |
| `@agent-sessions-popup-height` | `80%` | Popup height |
| `@agent-sessions-popup-title` | ` agent sessions ` | Popup title |

Set them before the `run-shell` line.

## How reopening works

Each agent gets its own resume command, mirroring `lc`'s table:

| Agent | Command |
| --- | --- |
| claude | `claude --resume <id>` |
| codex | `codex resume <id>` |
| droid | `droid --resume <id>` |
| opencode | `opencode --session <id>` |
| cursor | `cursor-agent --resume <id>` |
| copilot | `copilot --resume <id>` |
| grok | `grok --resume <id>` |
| kimi | `kimi --session <id>` |

The window starts in the session's recorded working directory, since agents
scope their sessions by directory. Gemini resumes by index rather than id, so
it has no entry — picking one opens its transcript in a pager instead.

Windows are tagged with `@agent-sessions-id`, which is how an already-open
session is found again. They use `remain-on-exit failed`, so if the agent's CLI
is missing the window stays put with the error rather than vanishing.

## Content search

`ctrl-f` shells out to ripgrep across every transcript. On a corpus of ~1800
sessions totalling 4.6 GB this takes 1–3 seconds; it is deliberately bound to a
key rather than run on every keystroke.

opencode is a special case: its session file holds only metadata, and the text
lives in `storage/part/`. Those are searched separately and mapped back to
their session, so opencode sessions are searchable like the rest.

## Preview

The preview shows the opening prompt and the most recent messages, with
harness-injected context (`<system-reminder>` blocks, AGENTS.md preambles)
stripped out so you see what was actually said.

Only the head and tail of a transcript are read, which keeps previews instant on
multi-hundred-megabyte files. When a content match falls outside that window,
the preview says so rather than pretending the match was not there.
