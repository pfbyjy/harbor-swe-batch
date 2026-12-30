#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -s /logs/artifacts/instruction.md
printf "1\n" > /logs/verifier/reward.txt
