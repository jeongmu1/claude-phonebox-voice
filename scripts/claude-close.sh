#!/bin/sh
# End a Claude session. Terminal stays open, and "claude --resume" continues the chat later.
#
# Usage: claude-close.sh <pid of the Claude session>
# Exit codes:
#   1  the process could not be ended
#   2  the pid is not a number
#   3  the process is not Claude
pid=$1

case "$pid" in
  '' | *[!0-9]*) exit 2 ;;
esac

process=$(ps -o comm= -p "$pid")
[ "$(basename "$process")" = claude ] || exit 3

kill -TERM "$pid" || exit 1
