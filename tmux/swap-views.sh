#!/bin/sh
set -eu

# Grouped sessions share window indices but select their active window independently.
source_view=$1
target_view=${2:-}
if [ -z "$target_view" ]; then
    if [ "$source_view" = main-1 ]; then
        target_view=$(tmux show-options -qv -t '=main-1:' @last-swap-peer)
        if [ -z "$target_view" ] || ! tmux has-session -t "=$target_view" 2>/dev/null; then
            target_view=side-top
        fi
    else
        target_view=main-1
    fi
    if ! tmux has-session -t "=$target_view" 2>/dev/null; then
        tmux display-message 'No matching main or secondary view'
        exit 0
    fi
fi
snapshot() {
    tmux display-message -p -t "=$1:" '#{session_group}:#{window_index}'
}
source_state=$(snapshot "$source_view")
target_state=$(snapshot "$target_view")
group=${source_state%:*}
if [ -z "$group" ] || [ "$group" != "${target_state%:*}" ]; then
    tmux display-message 'Swap requires two views in the same session group'
    exit 1
fi
if [ "$target_view" = main-1 ]; then
    tmux set-option -t '=main-1:' @last-swap-peer "$source_view"
elif [ "$source_view" = main-1 ]; then
    tmux set-option -t '=main-1:' @last-swap-peer "$target_view"
fi
tmux select-window -t "=$source_view:${target_state##*:}" \; select-window -t "=$target_view:${source_state##*:}"
