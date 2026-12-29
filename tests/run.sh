#!/bin/sh
# Run every check. Does not touch your own PhoneBox setup.
cd "$(dirname "$0")/.." || exit 1
failed=0

for script in setup.sh scripts/*.sh; do
  sh -n "$script" || failed=1
done

for test in tests/test_*.py; do
  echo "== $test"
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 "$test" || failed=1
done

exit $failed
