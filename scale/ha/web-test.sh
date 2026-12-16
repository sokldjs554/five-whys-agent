#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
dir=$(mktemp -d)
cp -r ../experiments/five-whys/site/. "$dir/"
cp -r ../experiments/five-whys/submission/site/. "$dir/"
cp ../experiments/five-whys/base/drizzle/*.sql "$dir/drizzle/"
cp -r site/. "$dir/"
cp -r ha/site/. "$dir/"
cd "$dir"
sha256sum --check SHA256SUMS
npm ci --prefix ui --no-audit
npm install --no-save --no-package-lock jsdom@26.1.0
export NODE_PATH="$PWD/ui/node_modules:$PWD/node_modules"
NEXT_TELEMETRY_DISABLED=1 npm run build --prefix ui
mkdir -p dist/server
node --input-type=module <<'NODE'
import fs from 'node:fs'
const bundled=['policy.mjs','pressure.mjs','field.mjs','quality.mjs','recheck.mjs','main.js'].map(name=>fs.readFileSync('worker/'+name,'utf8')
.replaceAll('export async function ','async function ').replaceAll('export function ','function ').replace(/^import [^;]+;/gm,'')).join('\n')
const files={}
for(const file of fs.readdirSync("ui/out",{recursive:true})){
 if(fs.statSync("ui/out/"+file).isFile())files['/'+file]=fs.readFileSync('ui/out/'+file).toString('base64')
}
fs.writeFileSync('dist/server/index.js',bundled+'\nconst FILES='+JSON.stringify(files)+';')
NODE
node scripts/field-test.mjs
node scripts/quality-test.mjs
node scripts/recheck-test.mjs
node scripts/recheck-ui.cjs
node scripts/retry.cjs
node scripts/feedback.cjs
node scripts/recycle.cjs
# No preview server, public credentials or network access during page tests.
sed '/^async function call/,$d' scripts/field-test.mjs >scripts/browser.mjs
cat "$root/ha/browser.mjs" >>scripts/browser.mjs
mkdir -p "$root/screens"
export SHOTS="$root/screens"
if [ "${INSTALL_BROWSER:-0}" = 1 ];then ui/node_modules/.bin/playwright install --with-deps chromium;fi
node scripts/browser.mjs
