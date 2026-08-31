#!/usr/bin/env bash
# tmux-agent-sessions — prefix + a opens a picker of your local coding-agent
# sessions (Claude Code, Codex, and the rest) and reopens the one you choose.
set -uo pipefail

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./scripts/helpers.sh
source "$CURRENT_DIR/scripts/helpers.sh"

key="$(tmux_option "@agent-sessions-key" "a")"
width="$(tmux_option "@agent-sessions-popup-width" "90%")"
height="$(tmux_option "@agent-sessions-popup-height" "80%")"
title="$(tmux_option "@agent-sessions-popup-title" " agent sessions ")"

tmux bind-key "$key" display-popup -E \
	-w "$width" -h "$height" \
	-T "$title" \
	"$CURRENT_DIR/scripts/picker.sh"
