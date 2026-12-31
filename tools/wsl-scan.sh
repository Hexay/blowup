#!/usr/bin/env bash
# usage: wsl-scan.sh JOBS PARALLEL BUDGET pkg...   Scan packages already installed under $Q_ROOT/<pkg>/venv, sandboxed.
# RESUME=1 skips packages that already have a result.
export JOBS=$1 PARALLEL=$2 BUDGET=$3; shift 3
export SRC=$(cd "$(dirname "$0")/.." && pwd)/src R=${Q_ROOT:-$HOME/quadratic-work} UV_DIR=$HOME/.local/share/uv/python
export OUT=$R/blowup-out; mkdir -p "$OUT"
one() {
  [ -n "$RESUME" ] && [ -s "$OUT/$1.json" ] && return
  ulimit -v 2500000 # per process, so junk input cannot exhaust the machine
  bwrap --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --proc /proc --dev /dev \
    --tmpfs /tmp --tmpfs /home --ro-bind "$UV_DIR" "$UV_DIR" --ro-bind "$R/$1/venv" /w/venv --ro-bind "$SRC" /src --bind "$OUT" /out \
    --unshare-all --die-with-parent --clearenv --setenv HOME /tmp --setenv PYTHONDONTWRITEBYTECODE 1 --setenv PYTHONPATH /src --setenv PATH /usr/bin \
    --chdir /tmp /w/venv/bin/python -W ignore -m blowup.cli "$1" --jobs "$JOBS" --budget "$BUDGET" --json "/out/$1.json" >"$OUT/$1.txt" 2>&1
}
export -f one
printf '%s\n' "$@" | xargs -P "$PARALLEL" -I{} bash -c 'one {}'
for p in "$@"; do echo "######"; cat "$OUT/$p.txt"; echo; done
