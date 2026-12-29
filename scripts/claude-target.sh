#!/bin/sh
# Remember which Claude session (pid) receives speech. Does not touch Terminal tabs.
case "$1" in ''|*[!0-9]*) exit 2 ;; esac
[ "$(basename "$(ps -o comm= -p "$1")")" = claude ] || exit 3
echo "$1" > "$(dirname "$0")/.claude-voice-target"
