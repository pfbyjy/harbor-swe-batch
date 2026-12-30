#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -s /logs/artifacts/scan.json
printf "1\n" > /logs/verifier/reward.txt
