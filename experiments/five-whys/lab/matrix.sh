#!/bin/bash
set -eu
mkdir -p ../runs
for profile in A B C D E; do
  PORT=19620 taskset -c 0-3 ../tools/bin/python load.py "$profile" matrix "../runs/$profile"
done
