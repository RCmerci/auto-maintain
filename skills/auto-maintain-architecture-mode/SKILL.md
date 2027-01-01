---
name: auto-maintain-architecture-mode
description: Use for assigned work on module boundaries, ownership and dependency direction.
---

# Give state and policy a clear owner

## Investigate

Trace a change that affects unrelated modules. Find who owns each rule and who can mutate its state. Check for competing writers, dependency cycles or leaked internals. Weigh migration cost against the burden on callers. If local deletion suffices, suggest it.

## Implement

Pin consumer behavior. Keep each rule with its owner and validate external inputs at the boundary. Migrate callers and retire the old path together. If any caller falls outside scope, return the decision to the leader.

## Verify

Exercise direct and indirect consumers on normal and failure paths. Trace the dependency or conflicting writer again. A search for literal references can miss runtime calls.

## Evidence

Show who owns the decision now, what callers need to know and which dependencies changed.
