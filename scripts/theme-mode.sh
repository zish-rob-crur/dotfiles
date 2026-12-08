#!/usr/bin/env bash
# Switch or sync macOS + Ghostty + tmux + Neovim + btop appearance.
#
# Usage:
#   theme-mode.sh toggle   # flip Light <-> Dark
#   theme-mode.sh light    # force Light (GitHub Light High Contrast)
#   theme-mode.sh dark     # force Dark (Everforest Dark Hard, fortified)
#   theme-mode.sh auto     # follow macOS sunrise/sunset automatic switching
#   theme-mode.sh sync     # sync tmux, Neovim and btop to current macOS mode
set -euo pipefail

DOTFILES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ACTION="${1:-toggle}"

current_mode() {
  if defaults read -g AppleInterfaceStyle 2>/dev/null | grep -q Dark; then
    printf 'dark\n'
  else
    printf 'light\n'
  fi
}

set_macos_dark() {
  local want_dark="$1"
  osascript -e "tell application \"System Events\" to tell appearance preferences to set dark mode to ${want_dark}" >/dev/null
}

sync_apps() {
  if command -v tmux >/dev/null 2>&1 && tmux list-sessions >/dev/null 2>&1; then
    "${DOTFILES_DIR}/tmux/apply-everforest-theme.sh" --force >/dev/null 2>&1 || true
  fi

  if [[ -x "${DOTFILES_DIR}/btop/auto-theme.sh" ]]; then
    "${DOTFILES_DIR}/btop/auto-theme.sh" --sync-only >/dev/null 2>&1 || true
  fi

  if command -v nvim >/dev/null 2>&1; then
    local nvim_dir="${TMPDIR%/}/nvim.${USER}"
    if [[ -d "${nvim_dir}" ]]; then
      local sock
      for sock in "${nvim_dir}"/*/nvim.*.0; do
        [[ -S "${sock}" ]] || continue
        nvim --headless --server "${sock}" \
          --remote-expr 'execute("lua pcall(function() require(\"user.theme\").apply() end)")' \
          >/dev/null 2>&1 &
      done
      wait
    fi
  fi
}

case "${ACTION}" in
  light)
    defaults write -g AppleInterfaceStyleSwitchesAutomatically -bool false 2>/dev/null || true
    set_macos_dark false
    sync_apps
    printf 'light\n'
    ;;
  dark)
    defaults write -g AppleInterfaceStyleSwitchesAutomatically -bool false 2>/dev/null || true
    set_macos_dark true
    sync_apps
    printf 'dark\n'
    ;;
  toggle)
    defaults write -g AppleInterfaceStyleSwitchesAutomatically -bool false 2>/dev/null || true
    if [[ "$(current_mode)" == "dark" ]]; then
      set_macos_dark false
      sync_apps
      printf 'light\n'
    else
      set_macos_dark true
      sync_apps
      printf 'dark\n'
    fi
    ;;
  auto)
    hour=$((10#$(date +%H)))
    if (( hour >= 7 && hour < 19 )); then
      set_macos_dark false
    else
      set_macos_dark true
    fi
    defaults write -g AppleInterfaceStyleSwitchesAutomatically -bool true
    sync_apps
    printf 'auto (%s)\n' "$(current_mode)"
    ;;
  sync)
    sync_apps
    current_mode
    ;;
  status)
    current_mode
    ;;
  *)
    printf 'usage: %s [toggle|light|dark|auto|sync|status]\n' "$0" >&2
    exit 2
    ;;
esac
