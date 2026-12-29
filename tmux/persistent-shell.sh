#!/bin/sh
set -eu
# The outer window ID survives renumbering and is shared by all of its panes.
case "${2:-}" in
    @*) id=${2#@} ;;
    *) echo "Missing outer tmux window ID" >&2; exit 1 ;;
esac
case "$id" in ''|*[!0-9]*) exit 1 ;; esac
session="window-$id"
if [ "$1" = --session ]; then
    printf '%s\n' "$session"
    exit 0
fi
config=$(dirname "$0")/popup.conf
unset TMUX TMUX_PANE
exec tmux -L "work-shell-$1" -f "$config" new-session -A -s "$session" -c "$PWD"
