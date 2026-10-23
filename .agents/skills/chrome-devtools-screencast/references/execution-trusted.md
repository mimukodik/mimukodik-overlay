# Trusted input in a prepared take

Read this when the app needs real MCP clicks or keys instead of the storyboard's synthetic events, in a prepared take with the transfer helper ([execution.md](execution.md#the-transfer-helper)). The separate effect calls themselves are in [manual-effects.md](manual-effects.md); a compiled story's `trusted` key route is in [story-compiler.md](story-compiler.md#key-steps).

Trusted input supplies the full ordered `trustedPlan` with original source indices,
actual tool/args, approved expected descriptions/checks and separately verified
end timing. Use `trusted-<index>`, its `check-<index>` when prepared, then `end` through
the same helper. Each prepared `checkFunction` must return its bound `result.ok:true`
before another operation or end is obtainable; missing or failed checks block
playback and whole completion. Actions without a prepared checker remain valid.
Report lists native operations in their prepared execution order, each with its
own state, exact tool/args and original `sourceIndex`/`sourceStep` association.
Several operations can share a source index without sharing completion. The
prepared end call has a separate row. Expected prose is labelled as a prepared
expectation, never proof of an app effect; source key steps are not reported as
played visual keycaps. A missing required check is pending, a false check failed,
a call not invoked by this adapter not-run, and a missing outcome unknown.
Interruption preserves verified operations and marks remaining unproved rows
interrupted. Compiled trusted run remains blocked. Missing checks or end results
leave execution incomplete. Save the final event log ([sounds.md](sounds.md#the-event-log)) before
`transferFunction(tools,'stop',prepared.snapshot)` on a successful take. Retain raw,
events, finishing and visual/audio QA independently; receipt success is not video QA.
