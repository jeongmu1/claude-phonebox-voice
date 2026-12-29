#!/bin/sh
# Remember which Claude session receives speech. Does not touch Terminal tabs.
#
# Usage: claude-target.sh <pid of the Claude session>
# Exit codes:
#   2  the pid is not a number
#   3  the process is not Claude
here=$(dirname "$0")
pid=$1

case "$pid" in
  '' | *[!0-9]*) exit 2 ;;
esac

process=$(ps -o comm= -p "$pid")
[ "$(basename "$process")" = claude ] || exit 3

echo "$pid" > "$here/.claude-voice-target"
