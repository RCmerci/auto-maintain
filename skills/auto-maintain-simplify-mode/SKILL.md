---
name: auto-maintain-simplify-mode
description: Use for assigned local simplifications that preserve behavior and ownership.
---

# Remove a concept a maintainer must track

## Investigate

Trace one operation. Look for unused branches, pass-through wrappers, duplicate rules or [redundant state](references/state-machines.md#investigate). Check indirect registration, generated references and runtime loading before proposing deletion. Flag uncertain reachability or ownership changes.

## Implement

Pin the outputs, errors and side effects. Remove the complete redundancy, including obsolete callers and fallbacks within scope. Preserve [observable state transitions](references/state-machines.md#implement). Return unexpected behavior changes to the leader.

## Verify

Replay normal and failure cases against the parent and frozen candidate. Compare outputs and effects. Check indirect consumers and stale references. For stateful changes, [replay the affected event sequences](references/state-machines.md#verify).

## Evidence

Show how the same operation now requires fewer concepts, branches or pieces of mutable state. Explain why removal was safe.
