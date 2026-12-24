#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
snapshots=${1:-}
if [[ "$snapshots" == --gpu ]];then snapshots="$here/../zerogpu"; export FW_REPLAY_GPU=1;fi
if [[ -n "$snapshots" ]];then snapshots=$(cd "$snapshots" && pwd);fi
scratch=$(mktemp -d)
echo "$scratch"
cp -R "$here/../../v25/." "$scratch/"
cp "$here"/../{fresh,challenge}.{json,sha256} "$here/check.mjs" "$scratch/"
cp "$here"/rescue*.mjs "$scratch/v25/"
git -C "$root" archive 11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb src | tar xf - -C "$scratch"
cd "$scratch"
for check in fixed probe fresh challenge;do shasum -a 256 -c "$check.sha256";done
PYTHONPATH=src python3 index.py
shasum -a 256 -c index.sha256
patch -p1 < "$here/../scope.patch"
node check.mjs "$snapshots"
