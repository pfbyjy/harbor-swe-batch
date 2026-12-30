#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -s /logs/artifacts/manifest.json
test -s /logs/artifacts/tasks.zip
printf "1\n" > /logs/verifier/reward.txt
