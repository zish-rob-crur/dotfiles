#!/bin/sh
# @raycast.schemaVersion 1
# @raycast.title Ghostty Layout Home
# @raycast.mode compact
# @raycast.packageName Ghostty

exec /opt/homebrew/bin/hs -A -t 45 -q -c 'return assert(require("ghostty_layout").apply("home"))'
