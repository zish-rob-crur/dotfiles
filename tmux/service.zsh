# Launched with zsh -f so interactive startup hooks run only after the service.
# Keep the supervisor alive when the terminal interrupts its foreground job.
trap ':' INT
name=$1
shift
command "$@"
result=$?
# Set the state before offering an interactive prompt. A later stop or start
# must never send input to, or replace, the user's shell.
printf '\n[popup-service] %s exited (%d)\n' "$name" "$result"
tmux set-option -p -t "$TMUX_PANE" @popup_finished 1 \; \
     rename-window -t "$TMUX_PANE" "zsh-$name" || exit 1
trap - INT
exec zsh -il
