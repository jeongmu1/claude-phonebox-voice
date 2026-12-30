#!/bin/sh
# Tell the voice app that a message button on the phone was pressed. Does nothing if the app is not running.
# Keep the signals the same as in app/Buttons.swift. macOS ignores them in a program that does not use them,
# so they never end an app that is still starting.
#
# Usage: claude-button.sh send|discard|again
case "$1" in
  send) signal=INFO ;;
  discard) signal=URG ;;
  again) signal=IO ;;
  *) exit 2 ;;
esac

pkill "-$signal" -x ClaudeListen
exit 0
