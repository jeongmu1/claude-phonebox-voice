#!/bin/sh
# Run every check. Does not touch your own PhoneBox setup.
cd "$(dirname "$0")/.." || exit 1
failed=0
for f in scripts/*.sh; do sh -n "$f" || failed=1; done
for f in tests/test_*.py; do
  echo "== $f"
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 "$f" || failed=1
done
exit $failed
