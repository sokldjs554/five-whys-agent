#!/bin/bash
# Deterministic release of the worker adapter, with independently verifiable source trees.
set -euo pipefail
base=77d2a25c4d12b8cb2cd997f44533663b84a5e38a
rev=af7c8f0b14042eb6a86fb64daf11cac82bc200a6
tmp=$(mktemp -d)
mkdir -p "$tmp/vendor/fivewhys-agent" "$tmp/release"
git archive "$base" src pyproject.toml README.md desk-demo/runs.json | tar xf - -C "$tmp/vendor/fivewhys-agent"
git archive "$rev" src | tar xf - -C "$tmp/release"
git diff --no-ext-diff --binary "$base" "$rev" -- src >"$tmp/evidence.patch"
cp -R deploy/v20.1/{backend,requirements.txt,render-build.sh} "$tmp/"
sed -i 's|^\./vendor/fivewhys-agent$|./release|' "$tmp/requirements.txt"
printf '%s\n' "$rev" > "$tmp/evidence.revision"
(
cd "$tmp"
export LC_ALL=C
find vendor/fivewhys-agent/src -type f |sort|xargs sha256sum > evidence.sha256
find release/src -type f |sort|xargs sha256sum > release.sha256
# Ship the source delta only. The original platform tree stays intact.
tar --owner=0 --group=0 --numeric-owner --mtime='@0' --mode=0600 -czf - backend/{agent,questions,phase,hosted,build_prefix}.py render-build.sh requirements.txt evidence.{revision,patch,sha256} release.sha256
) > "$1"
sha256sum "$1"
