#!/usr/bin/env bash
# Stages a copy. No hosted files, hosting manifest, encrypted records or production access.
set -eu
cd "$(dirname "$0")"
here=$PWD
work=$(mktemp -d ./ui-check-XXXXXXXX)
cp -r ../site/. "$work/"
cp -r site/. "$work/"
cp ../base/drizzle/*.sql "$work/drizzle"
cd "$work"
if [ ! -e ui/node_modules ]; then
 if [ -n "${FW_UI_MODULES:-}" ];then ln -s "$FW_UI_MODULES" ui/node_modules;else npm ci --prefix ui;fi
fi
if [ ! -e node_modules ];then
 if [ -n "${FW_TEST_MODULES:-}" ];then ln -s "$FW_TEST_MODULES" node_modules;else npm install --no-save --no-package-lock jsdom@26.1.0;fi
fi
export NODE_PATH="$PWD/ui/node_modules:$PWD/node_modules"
NEXT_TELEMETRY_DISABLED=1 npm run build --prefix ui
mkdir -p dist/server
node --input-type=module <<'NODE'
import fs from 'node:fs';
const bundled=['policy.mjs','pressure.mjs','quality.mjs','recheck.mjs','main.js'].map(name=>fs.readFileSync('worker/'+name,'utf8')
 .replaceAll("export async function ","async function ").replaceAll("export function ","function ").replace(/^import [^;]+;/gm,'')).join('\n');
fs.writeFileSync('dist/server/index.js',bundled+'\nconst FILES='+JSON.stringify({'/recheck.html':fs.readFileSync('ui/out/recheck.html').toString('base64')})+';');
NODE
node scripts/quality-test.mjs
node scripts/recheck-test.mjs
node scripts/recheck-ui.cjs
node scripts/retry.cjs
node scripts/feedback.cjs
node scripts/recycle.cjs
