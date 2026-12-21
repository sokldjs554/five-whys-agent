#!/bin/bash
set -eu
cd "$(dirname "$0")"
cp ../base/worker/quality.mjs worker/
cp ../base/drizzle/*.sql drizzle/
mkdir -p dist/server
if [ ! -e ui/node_modules ]; then npm ci --prefix ui; fi
if [ ! -e node_modules ]; then npm install --no-save --no-package-lock jsdom@26.1.0; fi
export NODE_PATH="$PWD/ui/node_modules:${NODE_PATH:-}"
if [ ! -e ui/out/recheck.html ]; then NEXT_TELEMETRY_DISABLED=1 npm run build --prefix ui; fi
# Minimal isolated test package. The live hosting manifest and owner records are intentionally excluded.
node --input-type=module <<'NODE'
import fs from 'node:fs';
const read=p=>fs.readFileSync(p,'utf8');
const bundled=['quality.mjs','recheck.mjs','main.js'].map(name=>read('worker/'+name).replaceAll('export function ','function ').replace(/^import [^;]+;/gm,'')).join('\n');
fs.writeFileSync('dist/server/index.js',bundled+'\nconst FILES='+JSON.stringify({'/recheck.html':fs.readFileSync('ui/out/recheck.html').toString('base64')})+';');
NODE
node scripts/recheck-test.mjs
node scripts/quality-test.mjs
node scripts/recheck-ui.cjs
