#!/bin/sh
# Send .claude-voice-text to the Claude session with the given pid, without bringing its tab or window to the front.
# The file is deleted only on success. The app uses that to tell whether it worked.
file="$(dirname "$0")/.claude-voice-text"
text=$(tr -d '\000-\037\177' < "$file") || exit 5
[ -n "$text" ] || exit 5
case "$1" in ''|*[!0-9]*) exit 2 ;; esac
[ "$(basename "$(ps -o comm= -p "$1")")" = claude ] || exit 3
# If Claude is suspended (Ctrl+Z) the shell would run the text, so do not send
case "$(ps -o stat= -p "$1")" in *+*) ;; *) exit 6 ;; esac
tty=$(ps -o tty= -p "$1" | tr -d ' ')
case "$tty" in ttys[0-9]*) ;; *) exit 4 ;; esac
/usr/bin/osascript - "/dev/$tty" "$text" <<'APPLESCRIPT'
on run argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is (item 1 of argv) then
          do script (item 2 of argv) in t
          return "ok"
        end if
      end repeat
    end repeat
  end tell
  error "tab not found"
end run
APPLESCRIPT
[ $? -eq 0 ] || exit 7
rm -f "$file"
