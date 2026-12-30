#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -s /logs/artifacts/decision.json
printf "1\n" > /logs/verifier/reward.txt
