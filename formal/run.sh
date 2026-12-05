#!/usr/bin/env bash
# Check the model. Needs java and tla2tools.jar (absolute path in $TLA_JAR). Terminal states are expected, so -deadlock.
# Expect: ReleaseKernel.cfg passes. Each bug cfg must report the named invariant as violated.
set -eu
cd "$(dirname "$0")"
run() { java -XX:+UseParallelGC -cp "$TLA_JAR" tlc2.TLC -nowarning -deadlock -workers 8 -config "$1" MC.tla; }
run ReleaseKernel.cfg | grep -E "Model checking completed|states generated|Error"
for pair in BugNoDomainCheck:NoTwoReleasesFromOneBase BugNoFence:NoStaleWrite \
            BugNoReadback:ReconciledOnlyWithEffect BugResend:NotSentMeansNothingSent \
            BugNoStop:StopMeansNoNewAttempt BugAbandonExposed:NoUnapprovedEffect; do
  cfg=${pair%%:*}; inv=${pair##*:}
  run "$cfg.cfg" | grep -q "Invariant $inv is violated" || { echo "bug variant $cfg NOT detected"; exit 1; }
  echo "bug variant $cfg detected ($inv): OK"
done
rm -rf states
