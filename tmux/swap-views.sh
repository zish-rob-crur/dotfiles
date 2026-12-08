#!/bin/sh
set -eu

# Grouped sessions share window indices but select their active window independently.
source_view=$1
target_view=$2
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
tmux select-window -t "=$source_view:${target_state##*:}" \; select-window -t "=$target_view:${source_state##*:}"
