#!/usr/bin/env bash
# Check the model. Needs java and tla2tools.jar (path in $TLA_JAR). Terminal states are expected, so -deadlock.
# Expect: ReleaseKernel.cfg passes. BugNoDomainCheck.cfg must report NoTwoReleasesFromOneBase violated.
set -eu
cd "$(dirname "$0")"
run() { java -XX:+UseParallelGC -cp "$TLA_JAR" tlc2.TLC -nowarning -deadlock -config "$1" MC.tla; }
run ReleaseKernel.cfg | grep -E "Model checking completed|states generated|Error"
! run BugNoDomainCheck.cfg | grep -q "Invariant NoTwoReleasesFromOneBase is violated" && { echo "mutation NOT detected"; exit 1; }
echo "mutation detected: OK"; rm -rf states
