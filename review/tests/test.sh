#!/bin/sh
set -eu
mkdir -p /logs/verifier
python3 -I -B /tests/record.py /tests/candidate /work/review.json /logs/verifier
