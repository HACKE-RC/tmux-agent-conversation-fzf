#!/usr/bin/env bash
# Nested picker for the agent and directory filters.
# Usage: filter.sh <state-file> <agents|dirs>
set -uo pipefail

CURRENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
state="${1:-}" kind="${2:-}"
[ -n "$state" ] && [ -n "$kind" ] || exit 0

mapfile -t values < <(
	"$CURRENT_DIR/state.py" "menu-$kind" "$state" | fzf \
		--ansi \
		--delimiter='\t' \
		--with-nth=2 \
		--multi \
		--reverse \
		--info=inline \
		--border=none \
		--prompt="$kind ❯ " \
		--header="tab: pick several · enter: apply · esc: keep current" |
		cut -f1
)

# esc leaves the filter untouched; picking "everything" clears it
[ "${#values[@]}" -gt 0 ] || exit 0
"$CURRENT_DIR/state.py" "set-$kind" "$state" "${values[@]}"
