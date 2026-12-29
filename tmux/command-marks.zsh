# Powerlevel10k emits OSC 133 A/C/D. Store a length and digest, never its text.
# A popup can inherit a different pane's TMUX_PANE.
[[ -o interactive && -n $TMUX_PANE && -n $TMUX && $TTY == "$(command tmux display-message -pt "$TMUX_PANE" '#{pane_tty}' 2>/dev/null)" ]] || return 0
typeset -g POWERLEVEL9K_TERM_SHELL_INTEGRATION=true
autoload -Uz add-zsh-hook
_dotfiles_command_size() {
  local line=$1
  [[ $line == *$'\n'* || $line == ' '* || $line == *' ' ]] && line=''
  local digest=''
  if [[ -n $line ]] && (( ${#line} < 8192 )); then
    digest=$(print -rn -- "$line" | command openssl dgst -sha256 2>/dev/null)
  fi
  command tmux set-option -pq -t "$TMUX_PANE" @last-command "${#line}:${digest##* }" 2>/dev/null
}
add-zsh-hook preexec _dotfiles_command_size
