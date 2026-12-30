#!/bin/sh
# Send .claude-voice-text to a Claude session, without bringing its tab or window to the front.
# The file is renamed to .claude-voice-typing before the text is typed, and deleted only on success. The app
# uses that to tell whether it worked, and whether the message can be sent again.
#
# The text is always passed as an argument. Never put it into a command or script: it would run as code.
#
# Usage: claude-send.sh <pid of the Claude session>
# Exit codes:
#   2  the pid is not a number
#   3  the process is not Claude
#   4  Claude does not run in a terminal
#   5  there is no text to send
#   6  Claude is suspended
#   7  Terminal did not take the text
#   8  Claude shows a question, and Return would accept the highlighted answer
#   9  the text is still in the input box
text_file="$(dirname "$0")/.claude-voice-text"
typing_file="$(dirname "$0")/.claude-voice-typing"
pid=$1

# Without control characters, so the text cannot press Return, Escape or Ctrl keys
saved_text() {
  tr -d '\000-\037\177' < "$text_file"
}

# The app makes a new file for every message, also when it sends the same text again.
# The id stays the same when the file is renamed
file_id() {
  /usr/bin/stat -f '%i' "$1" 2> /dev/null
}

this_file=$(file_id "$text_file")
text=$(saved_text) || exit 5
[ -n "$text" ] || exit 5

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

# Type $1 into the tab, followed by Return
type_text() {
  /usr/bin/osascript - "/dev/$tty" "$1" <<'APPLESCRIPT'
on run argv
  set wantedTty to item 1 of argv
  set typedText to item 2 of argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is wantedTty then
          do script typedText in t
          return "ok"
        end if
      end repeat
    end repeat
  end tell
  error "tab not found"
end run
APPLESCRIPT
}

# Print what the tab shows
read_tab() {
  /usr/bin/osascript - "/dev/$tty" <<'APPLESCRIPT'
on run argv
  set wantedTty to item 1 of argv
  tell application "Terminal"
    repeat with w in windows
      repeat with t in tabs of w
        if tty of t is wantedTty then return history of t
      end repeat
    end repeat
  end tell
end run
APPLESCRIPT
}

# True if the last prompt mark on the screen points at a numbered answer, as in "1. Yes".
# Unsent text may start with a number too, but only an answer has the next or previous number near it
asks_question() {
  read_tab | /usr/bin/python3 -c '
import re
import sys

screen = sys.stdin.buffer.read().decode("utf-8", "replace")
before, mark, after = screen.rpartition("\u276f")
marked = re.match(r"\s*(\d+)\.\s", after)
if not mark or not marked:
    sys.exit(1)

number = int(marked[1])
above = "\n".join(before.splitlines()[-40:])  # answers can have several lines
wanted, where = (2, after) if number == 1 else (number - 1, above)
sys.exit(0 if re.search(r"^\W*{}\.\s".format(wanted), where, re.M) else 1)
'
}

# True if the text is still in the input box, which is what follows the last prompt mark on the screen.
# Spaces are ignored because the box wraps long lines
unsent() {
  read_tab | /usr/bin/python3 -c '
import re
import sys

screen = sys.stdin.buffer.read().decode("utf-8", "replace")
after_prompt = screen.rsplit("\u276f", 1)[-1]
above_border = re.split("[\u2500\u2570]{3}", after_prompt)[0]  # hints below the box are not part of it
input_box = "".join(above_border.split())
end_of_text = "".join(sys.argv[1].split())[-8:]
still_there = end_of_text in input_box or "[Pastedtext" in input_box
sys.exit(0 if still_there else 1)
' "$text"
}

asks_question && exit 8

# "+" means that Claude is in the foreground of its terminal. If it is suspended (Ctrl+Z), the shell
# would get the text and run it, so do not send
case "$(ps -o stat= -p "$pid")" in
  *+*) ;;
  *) exit 6 ;;
esac

# The app deletes the text when it gives up waiting. Sending it after that would surprise the user
[ "$(file_id "$text_file")" = "$this_file" ] || exit 5
# Either this works or the app has deleted the file, so a message is never typed and also offered again
mv "$text_file" "$typing_file" 2> /dev/null || exit 5
if ! type_text "$text"; then
  # Empty tells the app that nothing was typed
  [ "$(file_id "$typing_file")" = "$this_file" ] && : > "$typing_file"
  exit 7
fi

# Claude treats long text as a paste and does not submit it. Press Return again until it is gone
for presses_left in 3 2 1 0; do
  sleep 0.5
  asks_question && break
  unsent || break
  [ "$presses_left" -gt 0 ] || exit 9
  type_text "" || exit 7
done

# It may already hold the next message
[ "$(file_id "$typing_file")" = "$this_file" ] && rm -f "$typing_file"
exit 0
