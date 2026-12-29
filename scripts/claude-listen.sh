#!/bin/sh
# Turn listening on or off
if pkill -x ClaudeListen; then exit 0; fi
exec /usr/bin/open -g "$(dirname "$0")/ClaudeListen.app"
