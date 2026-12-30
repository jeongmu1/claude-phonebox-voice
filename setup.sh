#!/bin/bash
# Installs, updates or removes the add-on without keeping a copy of the repository.
#
#   curl -fsSL https://raw.githubusercontent.com/jeongmu1/claude-phonebox-voice/main/setup.sh | bash
#
# Options for the installer go after "bash -s --", for example --lang ja or --uninstall.
# It downloads the latest release into a temporary folder, runs the installer there and deletes the folder.
set -euo pipefail

REPO=https://github.com/jeongmu1/claude-phonebox-voice

if [ -t 1 ]; then
  bold=$'\033[1m' red=$'\033[31m' green=$'\033[32m' plain=$'\033[0m'
else
  bold='' red='' green='' plain=''
fi

step() {
  printf '%s==>%s %s%s%s\n' "$green" "$plain" "$bold" "$1" "$plain"
}

stop() {
  printf '%sError:%s %s\n' "$red" "$plain" "$1" >&2
  exit 1
}

check_mac() {
  [ "$(uname -s)" = Darwin ] || stop "This add-on works only on a Mac."
  # Without the tools, /usr/bin/python3 and swiftc only open a window that offers to install them
  xcode-select -p > /dev/null 2>&1 ||
    stop "The Xcode Command Line Tools are missing. Run 'xcode-select --install', then try again."
}

# GitHub redirects /releases/latest to /releases/tag/<version>
latest_version() {
  local address
  address=$(curl -fsSL -o /dev/null -w '%{url_effective}' "$REPO/releases/latest") || return 1
  case "$address" in
    */releases/tag/*) echo "${address##*/}" ;;
    *) return 1 ;;
  esac
}

# GitHub counts downloads of files attached to a release, but not of the source archives it creates itself.
# The source archive is the fallback for a release without the attached file.
download() {
  curl -fsSL -o "$2" "$REPO/releases/download/$1/claude-phonebox-voice.tar.gz" 2> /dev/null ||
    curl -fsSL -o "$2" "$REPO/archive/refs/tags/$1.tar.gz"
}

# Everything is in a function that is called on the last line, so a download that stops half way runs nothing.
# The braces there make bash wait for the whole line, so no option gets lost.
main() {
  check_mac

  local version
  version=$(latest_version) || stop "Could not reach GitHub. Check your connection, then try again."

  folder=$(mktemp -d)
  trap 'rm -rf "$folder"' EXIT

  step "Downloading claude-phonebox-voice $version"
  download "$version" "$folder/release.tar.gz" ||
    stop "The download failed. Try again."
  mkdir "$folder/release"
  tar -xzf "$folder/release.tar.gz" -C "$folder/release" --strip-components 1

  step "Running the installer"
  "$folder/release/install-claude-phonebox-voice" "$@"
}

{ main "$@"; }
