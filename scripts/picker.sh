#!/usr/bin/env bash
# Fuzzy-pick a local coding-agent session and reopen it in a tmux window.
# Meant to be run inside `tmux display-popup -E`.
set -uo pipefail

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./helpers.sh
source "$CURRENT_DIR/helpers.sh"

LIST="$CURRENT_DIR/list.py"
STATE_TOOL="$CURRENT_DIR/state.py"
FILTER="$CURRENT_DIR/filter.sh"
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
agent_key="$(tmux_option "@agent-sessions-agent-key" "ctrl-a")"
dir_key="$(tmux_option "@agent-sessions-dir-key" "ctrl-d")"
sort_key="$(tmux_option "@agent-sessions-sort-key" "ctrl-s")"
here_key="$(tmux_option "@agent-sessions-here-key" "ctrl-t")"
reset_key="$(tmux_option "@agent-sessions-reset-key" "ctrl-r")"
pager_key="$(tmux_option "@agent-sessions-pager-key" "ctrl-o")"
scope="$(tmux_option "@agent-sessions-scope" "all")"
sort_mode="$(tmux_option "@agent-sessions-sort" "recent")"
remember="$(tmux_option "@agent-sessions-remember" "on")"

# Filters and sort live in a state file whose path is baked into the bindings,
# so every key mutates the same settings and the list reloads from them. That
# file is persistent by default, which is what carries filters between popups.
if [ "$remember" = "on" ]; then
	STATE="$("$STATE_TOOL" path -)"
else
	STATE="$(mktemp -t agent-sessions-state.XXXXXX)"
	trap 'rm -f "$STATE"' EXIT
fi
q_state="$(printf '%q' "$STATE")"

start_dir="$(tmux display-message -p '#{pane_current_path}' 2>/dev/null)"
[ -d "$start_dir" ] || start_dir="$PWD"

# The key hints are laid out on a grid, so they need the width they will be
# drawn in. fzf puts the footer under the list column only, not under the
# preview, so that is the popup's inner width minus the preview's share.
preview_pct="$(tmux_option "@agent-sessions-preview-width" "55")"
case "$preview_pct" in '' | *[!0-9]*) preview_pct=55 ;; esac
popup_width="$(tmux_option "@agent-sessions-popup-width" "90%")"
client_width="$(tmux display-message -p '#{client_width}' 2>/dev/null)"
case "$client_width" in '' | *[!0-9]*) client_width=100 ;; esac
case "$popup_width" in
*%) inner=$((client_width * ${popup_width%\%} / 100 - 4)) ;;
*[!0-9]*) inner=$((client_width - 4)) ;;
*) inner=$((popup_width - 4)) ;;
esac
list_width=$((inner * (100 - preview_pct) / 100 - 2))
[ "$list_width" -ge 20 ] || list_width=20

keys=("search=$search_key" "agent=$agent_key" "dir=$dir_key" "sort=$sort_key"
	"here=$here_key" "reset=$reset_key" "pager=$pager_key")

if [ -f "$STATE" ]; then
	"$STATE_TOOL" reopen "$STATE" "${keys[@]}"
else
	"$STATE_TOOL" init "$STATE" "${keys[@]}"
	"$STATE_TOOL" set-sort "$STATE" "$sort_mode"
	[ "$scope" = "dir" ] && "$STATE_TOOL" set-dirs "$STATE" "$start_dir"
fi

reload="reload($LIST --state $q_state)"
rehead="transform-header($STATE_TOOL header $q_state)"

out="$(
	"$LIST" --state "$STATE" | fzf \
		--ansi \
		--delimiter='\t' \
		--with-nth=7 \
		--prompt='sessions ❯ ' \
		--header="$("$STATE_TOOL" header "$STATE")" \
		--footer="$("$STATE_TOOL" footer "$STATE" "$list_width")" \
		--footer-border=line \
		--no-multi \
		--reverse \
		--info=inline \
		--border=none \
		--expect="$pager_key" \
		--preview="$PREVIEW {1} {2} {3} {6}" \
		--preview-window="right:${preview_pct}%:wrap" \
		--bind="${search_key}:execute-silent($STATE_TOOL set-match $q_state {q})+$reload+clear-query+$rehead" \
		--bind="${agent_key}:execute($FILTER $q_state agents)+$reload+$rehead" \
		--bind="${dir_key}:execute($FILTER $q_state dirs)+$reload+$rehead" \
		--bind="${sort_key}:execute-silent($STATE_TOOL cycle-sort $q_state)+$reload+$rehead" \
		--bind="${here_key}:execute-silent($STATE_TOOL set-dirs $q_state $(printf '%q' "$start_dir"))+$reload+$rehead" \
		--bind="${reset_key}:execute-silent($STATE_TOOL reset $q_state)+$reload+clear-query+$rehead"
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
