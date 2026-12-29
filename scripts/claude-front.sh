#!/bin/sh
# Bring the Terminal tab of a Claude session to the front, and remember that it receives speech.
#
# Usage: claude-front.sh <pid of the Claude session>
# Exit codes:
#   2  the pid is not a number
#   3  the process is not Claude
#   4  Claude does not run in a terminal
#   other: from osascript, for example when Terminal has no such tab
here=$(dirname "$0")
pid=$1

case "$pid" in
  '' | *[!0-9]*) exit 2 ;;
esac

process=$(ps -o comm= -p "$pid")
[ "$(basename "$process")" = claude ] || exit 3

tty=$(ps -o tty= -p "$pid" | tr -d ' ')
case "$tty" in
  ttys[0-9]*) ;;
  *) exit 4 ;;
esac

echo "$pid" > "$here/.claude-voice-target"

exec /usr/bin/osascript - "/dev/$tty" <<'APPLESCRIPT'
on run argv
  set wantedTty to item 1 of argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is wantedTty then
          set selected of t to true
          set index of w to 1
          activate
          return "ok"
        end if
      end repeat
    end repeat
  end tell
  error "tab not found"
end run
APPLESCRIPT
