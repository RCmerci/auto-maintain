---
name: auto-maintain-state-machine-mode
description: Use for assigned work on lifecycle invariants, invalid transitions and progress.
---

# Check reachable states and progress

## Investigate

Trace state owners, including scattered flags. Derive safety and progress guarantees from the contract. Check which events, guards and effects can lead to an illegal state or prevent progress. Try duplicate, late or reordered events around cancellation, retry and restart.

When direct replay cannot cover the interleavings, consider a bounded model such as TLA+ in scratch. Reproduce counterexamples in real code before proposing a repair.

## Implement

Repair the assigned, reproduced violation. Make impossible combinations unrepresentable where practical. Preserve legal transitions and capture the failing event sequence in a regression check.

## Verify

Replay the violating sequence and nearby legal paths. If using a model, compare its actions and atomicity with the implementation. Distinguish model drift from product defects.

## Evidence

Give the shortest known violating path, expected and observed effects, progress assumptions, explored bounds and untested orders.
