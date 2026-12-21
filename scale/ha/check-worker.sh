#!/bin/bash
# Verify both public worker bundles offline. No deployment or runtime credentials.
set -euo pipefail
cd "$(dirname "$0")"/..
d=$(mktemp -d)
mkdir -p "$d/backend"
tar -C ../experiments/five-whys/base/runner -cf - backend/{agent,questions,phase,hosted,build_prefix}.py render-build.sh requirements.txt | tar -C "$d" -xf -
for v in v19 v20;do
 if test "$v" = v20;then cp ha/adapter/backend/*.py "$d/backend/";fi
 tar -C "$d" --owner=0 --group=0 --numeric-owner --mtime='@0' --mode=0600 -czf "$d/$v.tar.gz" backend/{agent,questions,phase,hosted,build_prefix}.py render-build.sh requirements.txt
done
cd "$d"
sha256sum -c <<'HASH'
01cbb248ed1186555ba9f1d903d46c71ca57790013641cd9113f1bd2041af200  v19.tar.gz
9af13bed027a3787ef9d828b88ad616f976a5130e45ec2417924181d0b56b233  v20.tar.gz
HASH
