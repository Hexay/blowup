#!/usr/bin/env bash
# usage: wsl-install.sh LIST   Install each PyPI project in LIST into $Q_ROOT/<import name>/venv and write $Q_ROOT/imports.txt.
# Wheels only, so no project's setup code runs outside the scan sandbox.
export R=${Q_ROOT:-$HOME/blowup-top} HERE=$(cd "$(dirname "$0")" && pwd); mkdir -p "$R/.new"
one() {
  local v="$R/.new/$1/venv"
  mkdir -p "$R/.new/$1"
  [ -x "$v/bin/python" ] || uv venv -q --python 3.12 "$v" || { echo "FAILED venv $1"; return; }
  VIRTUAL_ENV=$v timeout 120 uv pip install -q --only-binary :all: "$1" 2>"$R/.new/$1/log" || { echo "FAILED install $1: $(tail -1 "$R/.new/$1/log" | cut -c1-120)"; return; }
  "$v/bin/python" -I "$HERE/import_names.py" "$1"
}
export -f one
tr -d '\r' < "$1" | xargs -P 6 -I{} bash -c 'one {}' > "$R/install.log"
grep -h '^IMPORT ' "$R/install.log" | while read -r _ project module; do
  [ -e "$R/$module" ] || ln -s ".new/$project" "$R/$module"; echo "$module"
done | sort -u > "$R/imports.txt"
echo "importable: $(wc -l < "$R/imports.txt")"; grep -h '^FAILED\|^SKIP' "$R/install.log"
