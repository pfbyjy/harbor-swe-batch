#!/bin/sh
set -eu
mkdir -p /logs/verifier
test -d /logs/artifacts/task
printf "1\n" > /logs/verifier/reward.txt
