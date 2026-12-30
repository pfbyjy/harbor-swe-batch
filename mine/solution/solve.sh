#!/bin/sh
set -eu
mkdir -p /logs/artifacts
python3 -B /solution/run.py /solution/in /logs/artifacts
