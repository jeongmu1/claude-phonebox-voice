#!/bin/sh
# Turn listening on or off: quit the voice app if it is running, start it if not.
here=$(dirname "$0")

if pkill -x ClaudeListen; then
  exit 0
fi
exec /usr/bin/open -g "$here/ClaudeListen.app"
