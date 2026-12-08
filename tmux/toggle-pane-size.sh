#!/usr/bin/env bash
set -eu

pane=$1
saved=$(tmux show-option -wqv -t "$pane" @zish_saved_layout)
if [[ -n "$saved" ]]; then
    # tmux 3.8's JSON layout records pane IDs. Applying an old layout after
    # a split, close, or replacement can fail or assign sizes to other panes.
    current=$(tmux display-message -p -t "$pane" '#{window_layout}')
    pane_ids() { grep -oE '"I":"%[0-9]+"' <<<"$1" || true; }
    if [[ "$(pane_ids "$saved")" == "$(pane_ids "$current")" ]] &&
        tmux select-layout -t "$pane" "$saved" 2>/dev/null; then
        tmux set-option -wu -t "$pane" @zish_saved_layout
        exit 0
    fi
    # Start a fresh toggle from the current layout on this same keypress.
    tmux set-option -wu -t "$pane" @zish_saved_layout
fi

read -r width height window_width window_height count zoomed <<<"$(tmux display-message -p -t "$pane" '#{pane_width} #{pane_height} #{window_width} #{window_height} #{window_panes} #{window_zoomed_flag}')"
(( count > 1 && !zoomed )) || exit 0

# Keep a pane that already spans more than 70% on either axis at its current size.
cols=$((window_width * 70 / 100))
rows=$((window_height * 70 / 100))
(( cols > width )) || cols=$width
(( rows > height )) || rows=$height
(( cols > width || rows > height )) || exit 0

tmux set-option -wF -t "$pane" @zish_saved_layout '#{window_layout}' \; \
    resize-pane -t "$pane" -x "$cols" -y "$rows"
