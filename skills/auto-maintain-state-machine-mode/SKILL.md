---
name: auto-maintain-state-machine-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify lifecycle invariants and repairs to invalid transitions.
---

# Check reachable states and progress

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Use the read-only methods in `investigation.md` and `$principle-model-the-domain` to locate state owners, including scattered flags. Enumerate states, events, guards, transitions, and effects.
- Derive safety and liveness properties from the contract. Check illegal combinations, unreachable states, missing edges, unintended terminal states, deadlocks, and livelocks.
- Explore duplicate, late, and reordered events around cancellation, retry, and restart. Name progress assumptions and distinguish valid terminal states.
- For complex interleavings, consult the modeling guidance in `$create-formal-verification-skill`. Use `$statechart` with TLA+ when available and appropriate. Keep models in scratch. Do not create skills.
- Replay potential counterexamples against real code before recommending a repair. Separate model drift from an implementation failure.

## Implement

- Repair only an assigned, reproduced violation. Use `$principle-foundational-thinking` for ownership and `$principle-type-system-discipline` to exclude impossible combinations where practical.
- Encode the failing event sequence as a regression check. Preserve the property and legal transitions.

## Verify

- Compare model actions and atomicity with current code. Use drift analysis from `$maintain-formal-verification-skill` for existing checks. Distinguish model drift from product defects.
- Replay counterexamples against the implementation. Check the original failure and neighboring legal paths after a repair. State explored bounds and untested orders.

## Evidence

Use `verification.py run` with the assigned model, configuration, bounds and result fields. Interpret the trace against the implementation and explain which interleavings were explored.

Return a Mermaid state diagram with events and guards, the shortest observed violating path if any, and expected versus actual states and effects. Include runnable reproduction steps and model limits. For a repair, also supply your side of the product replay. Capture visible symptoms with matched screenshots or real-time clips.

## Skip when

Skip speculative rewrites or formal modeling when a small direct replay suffices. A model-only counterexample warrants investigation before any product repair.
