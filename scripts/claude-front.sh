#!/bin/sh
# Bring the Terminal tab of the Claude session with the given pid to the front.
case "$1" in ''|*[!0-9]*) exit 2 ;; esac
[ "$(basename "$(ps -o comm= -p "$1")")" = claude ] || exit 3
tty=$(ps -o tty= -p "$1" | tr -d ' ')
case "$tty" in ttys[0-9]*) ;; *) exit 4 ;; esac
echo "$1" > "$(dirname "$0")/.claude-voice-target"
exec /usr/bin/osascript - "/dev/$tty" <<'APPLESCRIPT'
on run argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is (item 1 of argv) then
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
