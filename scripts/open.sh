#!/usr/bin/env bash
# Reopen a coding-agent session in a new tmux window.
# Usage: open.sh <path> <agent> <id> <cwd> <title> [--pager]
set -uo pipefail

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./helpers.sh
source "$CURRENT_DIR/helpers.sh"

path="${1:-}" agent="${2:-}" id="${3:-}" cwd="${4:-}" title="${5:-}" mode="${6:-}"
[ -n "$path" ] || exit 0

reuse="$(tmux_option "@agent-sessions-reuse" "on")"

# How each agent reopens a session by id, mirroring lc's own resume table.
resume_argv() {
	case "$1" in
	claude) printf 'claude --resume %q' "$id" ;;
	codex) printf 'codex resume %q' "$id" ;;
	droid) printf 'droid --resume %q' "$id" ;;
	opencode) printf 'opencode --session %q' "$id" ;;
	cursor) printf 'cursor-agent --resume %q' "$id" ;;
	copilot) printf 'copilot --resume %q' "$id" ;;
	grok) printf 'grok --resume %q' "$id" ;;
	kimi) printf 'kimi --session %q' "$id" ;;
	*) printf '' ;;  # gemini and friends resume by index, not id
	esac
}

pager_command() {
	if command -v less >/dev/null 2>&1; then
		printf '%q %q' "${PAGER:-less}" "$path"
	else
		printf 'cat %q; read -r' "$path"
	fi
}

window_name() {
	local name="${title:-$agent}"
	name="$(printf '%s' "$name" | tr -d '\n' | cut -c1-24)"
	printf '%s:%s' "$agent" "${name:-$id}"
}

main() {
	local cmd window start
	if [ "$reuse" = "on" ]; then
		window="$(tmux list-windows -F '#{window_id}	#{@agent-sessions-id}' 2>/dev/null |
			awk -F'\t' -v want="$id" '$2 == want { print $1; exit }')"
		if [ -n "$window" ] && [ "$mode" != "--pager" ]; then
			tmux select-window -t "$window"
			return
		fi
	fi

	if [ "$mode" = "--pager" ]; then
		cmd="$(pager_command)"
	else
		cmd="$(resume_argv "$agent")"
		if [ -z "$cmd" ]; then
			tmux display-message "agent-sessions: $agent cannot resume by id — opening the transcript"
			cmd="$(pager_command)"
		fi
	fi

	# agents scope sessions by working directory, so start the window there
	start="$cwd"
	[ -d "$start" ] || start="$HOME"

	window="$(tmux new-window -P -F '#{window_id}' -c "$start" -n "$(window_name)" "$cmd")" || {
		tmux display-message "agent-sessions: could not open a window"
		exit 1
	}
	[ "$mode" = "--pager" ] || tmux set-option -w -t "$window" @agent-sessions-id "$id"
	tmux set-option -w -t "$window" automatic-rename off
	# a missing agent binary would otherwise close the window before you can read why
	tmux set-option -w -t "$window" remain-on-exit failed 2>/dev/null
}

main
