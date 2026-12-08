#!/bin/sh
# @raycast.schemaVersion 1
# @raycast.title Toggle Light / Dark Theme
# @raycast.mode compact
# @raycast.packageName Appearance

mode="$("$HOME/GitHubRepos/dotfiles/scripts/theme-mode.sh" toggle)"
printf "Switched theme to %s\n" "$mode"
