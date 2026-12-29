#!/usr/bin/env bash
set -euo pipefail

force=0
while (($# > 0)); do
  case "$1" in
    --force)
      force=1
      shift
      ;;
    *)
      printf 'usage: %s [--force]\n' "$0" >&2
      exit 2
      ;;
  esac
done

mode="${TMUX_EVERFOREST_MODE:-auto}"
dark_background="${TMUX_EVERFOREST_DARK_BACKGROUND:-hard}"
light_background="github-light-high-contrast"

detect_mode() {
  if [[ "${mode}" == "dark" || "${mode}" == "light" ]]; then
    printf '%s\n' "${mode}"
    return
  fi

  if [[ "$(uname -s)" == "Darwin" ]] && defaults read -g AppleInterfaceStyle 2>/dev/null | grep -q Dark; then
    printf 'dark\n'
  else
    printf 'light\n'
  fi
}

theme_mode="$(detect_mode)"

if [[ "${theme_mode}" == "dark" ]]; then
  theme_background="${dark_background}"
  case "${dark_background}" in
    soft)
      bg="#333c43"
      bg1="#3a464c"
      bg2="#55646b"
      ;;
    medium)
      bg="#2d353b"
      bg1="#343f44"
      bg2="#526066"
      ;;
    *)
      # Match Ghostty's Everforest Dark Hard (#1e2326) with lifted contrast for window glare.
      bg="#1e2326"
      bg1="#272e33"
      bg2="#56635f"
      ;;
  esac

  fg="#e6dcc4"
  muted="#a7b4ab"
  accent="#83c092"
  yellow="#dbbc7f"
  selected_fg="${bg}"
else
  # GitHub Light High Contrast: crisp black-on-white for daylight / low-brightness side monitors.
  theme_background="${light_background}"
  bg="#ffffff"
  bg1="#eaeef2"
  bg2="#8c959f"
  fg="#0e1116"
  muted="#32383f"
  accent="#0349b4"
  yellow="#744500"
  selected_fg="#ffffff"
fi

current_mode="$(tmux show -gqv @everforest-mode || true)"
current_background="$(tmux show -gqv @everforest-background || true)"
if [[ "${force}" -eq 0 && "${current_mode}" == "${theme_mode}" && "${current_background}" == "${theme_background}" ]]; then
  exit 0
fi

tmux \
  set -g @everforest-mode "${theme_mode}" \; \
  set -g @everforest-background "${theme_background}" \; \
  set -g @minimal-tmux-fg "${selected_fg},bold" \; \
  set -g @minimal-tmux-bg "${accent}" \; \
  set -g window-status-separator "#[fg=${bg2}]│" \; \
  set -g @minimal-tmux-status-left-extra " #[none,fg=${bg2}]│#[fg=${accent},bold]#{@pane-layout-signal} #{=/24/...:#{?#{==:#{pane_current_path},#{HOME}},~,#{b:pane_current_path}}}#{?window_zoomed_flag, 󰊓 ,}#{@codex-badge}#[none,fg=${bg2}] │"

minimal_tmx="${HOME}/.tmux/plugins/minimal-tmux-status/minimal.tmux"
if [[ -x "${minimal_tmx}" ]]; then
  "${minimal_tmx}" >/dev/null 2>&1 || true
fi

continuum_save="${HOME}/.tmux/plugins/tmux-continuum/scripts/continuum_save.sh"
if [[ -x "${continuum_save}" ]]; then
  status_right="#(${continuum_save})"
else
  status_right=""
fi

tmux \
  set -g status-position bottom \; \
  set -g status on \; \
  set -g status-style "fg=${fg},bg=${bg1}" \; \
  set -g window-status-style "fg=${muted},bg=default" \; \
  set -g window-status-current-style "fg=${accent},bg=default,bold" \; \
  set -g window-status-activity-style "fg=${yellow},bg=default" \; \
  set -g message-style "fg=${selected_fg},bg=${accent}" \; \
  set -g message-command-style "fg=${fg},bg=${bg1}" \; \
  setw -g mode-style "bg=${accent},fg=${selected_fg}" \; \
  setw -g copy-mode-selection-style "bg=${yellow},fg=${selected_fg},bold" \; \
  set -g clock-mode-colour "${accent}" \; \
  set -g window-style "bg=default" \; \
  set -g window-active-style "bg=default" \; \
  set -g pane-border-style "fg=${bg2},bg=default" \; \
  set -g pane-active-border-style "fg=${accent},bg=default,bold" \; \
  set -g @zish-pane-label-active-style "fg=${selected_fg},bg=${accent},bold" \; \
  set -g @zish-pane-label-inactive-style "fg=${muted},bg=default" \; \
  set -g display-panes-colour "${muted}" \; \
  set -g display-panes-active-colour "${accent}" \; \
  set -g status-right "${status_right}" \; \
  refresh-client -S
