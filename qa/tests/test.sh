#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -s /logs/artifacts/report.json
test -s /logs/artifacts/allow.json
printf '1\n' > /logs/verifier/reward.txt
