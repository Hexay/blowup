#!/usr/bin/env bash
# Run the test suite in WSL from a copy, outside the Windows filesystem. Test files run at the same time.
# usage: wsl-test.sh [pytest arguments]   With arguments, runs pytest once with those.
SRC=$(cd "$(dirname "$0")/.." && pwd); W=~/quadratic-work/blowup-dev; mkdir -p "$W"
RUN=$(mktemp -d "$W/run.XXXXXX"); trap 'rm -rf "$RUN"' EXIT
(cd "$SRC" && tar cf - --exclude=.git --exclude=.venv .) | tar xf - -C "$RUN" || exit 1
[ -x "$W/venv/bin/python" ] || { uv venv -q --python 3.12 "$W/venv" && VIRTUAL_ENV=$W/venv uv pip install -q pytest; } || exit 1
export PYTHONDONTWRITEBYTECODE=1
check() { timeout 110 "$W/venv/bin/python" -m pytest -q -p no:cacheprovider --durations=3 "$@"; }
cd "$RUN" || exit 1
if [ $# -gt 0 ]; then check "$@"; exit; fi
files=(tests/test_*.py) pids=() failed=0
for file in "${files[@]}"; do check "$file" >"$RUN/$(basename "$file").log" 2>&1 & pids+=($!); done
for i in "${!files[@]}"; do
  wait "${pids[$i]}" || failed=1
  echo "== ${files[$i]}"; cat "$RUN/$(basename "${files[$i]}").log"
done
exit $failed
