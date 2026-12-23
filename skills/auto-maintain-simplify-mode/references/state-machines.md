# Simplify a state machine

## Investigate

Use `$principle-model-the-domain` to identify the owner and the facts it must remember. Look for stored values that can be derived, unreachable transitions, and phases that appear equivalent. Ask which next event or sequence could distinguish them.

For complex event orderings, use `$statechart` with a TLA+ model when available. A shared chart label can hide different behavior. Check the underlying transitions.

## Implement

Derive redundant flags from the authoritative state. Merge phases only when the same event sequences preserve allowed actions, outputs, effects, and progress. Keep ownership intact. Report any existing invalid transition to the leader separately.

## Verify

Replay the same sequences on both implementations. Include the event most likely to expose a lost distinction, such as a late completion after cancellation. Compare errors, effect counts, and whether the operation can still finish. State any limits of the replay or model.
