#!/usr/bin/env sh
# Break current pane out into its own window, inserted before window $1.
# If $1 is above the highest window index, the new window goes at the end.
# Follows the new window.

target="$1"

if [ "$(tmux display-message -p '#{window_panes}')" -le 1 ]; then
    tmux display-message "Only one pane in this window"
    exit 0
fi

last=$(tmux list-windows -F '#I' | sort -n | tail -n 1)

if [ "$target" -gt "$last" ]; then
    tmux break-pane -a -t ":$last"
else
    tmux break-pane -b -t ":$target"
fi
