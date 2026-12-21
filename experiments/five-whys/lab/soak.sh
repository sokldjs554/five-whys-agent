#!/bin/bash
set -eu
PORT=19630 taskset -c 4 ../tools/bin/python load.py C soak ../runs/stable
