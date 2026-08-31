#!/usr/bin/env bash
# Fuzzy-pick a local coding-agent session and reopen it in a tmux window.
# Meant to be run inside `tmux display-popup -E`.
set -uo pipefail

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./helpers.sh
source "$CURRENT_DIR/helpers.sh"

LIST="$CURRENT_DIR/list.py"
PREVIEW="$CURRENT_DIR/preview.py"
OPEN="$CURRENT_DIR/open.sh"

die() {
	tmux display-message "agent-sessions: $1"
	exit 1
}

command -v fzf >/dev/null 2>&1 || die "fzf is not installed"
command -v lc >/dev/null 2>&1 ||
	die "lc is not on PATH — install it with: uv tool install list-coding-agents"

search_key="$(tmux_option "@agent-sessions-search-key" "ctrl-f")"
reset_key="$(tmux_option "@agent-sessions-reset-key" "ctrl-r")"
here_key="$(tmux_option "@agent-sessions-here-key" "ctrl-t")"
pager_key="$(tmux_option "@agent-sessions-pager-key" "ctrl-o")"
scope="$(tmux_option "@agent-sessions-scope" "all")"

start_dir="$(tmux display-message -p '#{pane_current_path}' 2>/dev/null)"
[ -d "$start_dir" ] || start_dir="$PWD"

initial=("$LIST")
prompt='sessions ❯ '
if [ "$scope" = "dir" ]; then
	initial=("$LIST" --cwd "$start_dir")
	prompt='here ❯ '
fi

header="enter: reopen   ${search_key}: search contents   ${here_key}: this dir   ${reset_key}: all   ${pager_key}: transcript"

out="$(
	"${initial[@]}" | fzf \
		--ansi \
		--delimiter='\t' \
		--with-nth=7 \
		--prompt="$prompt" \
		--header="$header" \
		--no-multi \
		--reverse \
		--info=inline \
		--border=none \
		--expect="$pager_key" \
		--preview="$PREVIEW {1} {2} {3} {6}" \
		--preview-window='right:55%:wrap' \
		--bind="${search_key}:reload($LIST --match {q})+clear-query+change-prompt(content ❯ )" \
		--bind="${reset_key}:reload($LIST)+clear-query+change-prompt(sessions ❯ )" \
		--bind="${here_key}:reload($LIST --cwd $(printf '%q' "$start_dir"))+clear-query+change-prompt(here ❯ )"
)"
[ $? -eq 0 ] || exit 0

# --expect puts the pressed key on the first line; empty means Enter
pressed="$(printf '%s\n' "$out" | sed -n '1p')"
selection="$(printf '%s\n' "$out" | sed -n '2p')"
[ -n "$selection" ] || exit 0

mode=""
[ "$pressed" = "$pager_key" ] && mode="--pager"

IFS=$'\t' read -r path agent id cwd title _query _display <<<"$selection"
[ -n "$path" ] || exit 0
"$OPEN" "$path" "$agent" "$id" "$cwd" "$title" $mode
