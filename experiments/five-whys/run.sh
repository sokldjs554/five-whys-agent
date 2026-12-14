#!/bin/bash
set -eu
cd "$(dirname "$0")"
export RUNPY="$PWD/runner-env/bin/python" QWEN_HOME="$PWD/base/runner/runtime" BASE="$PWD/base"
mkdir -p runs
case "${1:-trial}" in
  matrix|soak) cd lab; bash "$1.sh" ;;
  verify) cd tuned; bash verify.sh ;;
  trial) cd lab; ../tools/bin/python load.py C trial ../runs/smoke ;;
  *) echo "usage: bash run.sh trial|matrix|soak|verify"; exit 1 ;;
esac
