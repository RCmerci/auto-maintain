---
name: auto-maintain-reliability-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify failure recovery, idempotency, and resource lifetimes.
---

# Preserve guarantees through interruptions

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Name a guarantee, its owner, and the boundary between a side effect and acknowledgment. Inspect crashes, partial writes, timeouts, cancellation, retry, disconnection, restart, and shutdown.
- Identify competing writers, stranded jobs, duplicate effects, and leaked memory, handles, connections, or processes. Use `runtime-forensics.md` for a live retention diagnosis.
- Reproduce one plausible failure in an isolated fixture with synthetic data. Inject faults only into owned test instances. Use doubles for external effects. Never disrupt shared services.

## Implement

- Apply `$principle-fix-root-causes` and `$principle-boundary-discipline` to the first violated guarantee. Use `$principle-make-operations-idempotent` where operations can repeat.
- For competing writers, use `$principle-separate-before-serializing-shared-state`. Preserve legitimate errors and cancellation. Avoid hiding failures behind retries.

## Verify

- Replay the fault, retry or restart, and run an uninterrupted control. Compare durable state, effect counts, pending work, and resource release after recovery.
- For leaks, repeat the relevant lifecycle within budget. Compare resources after warmup and after cleanup at consistent intervals. Separate bounded caches from continuing growth.

## Evidence

Use `verification.py trace` within individual attempts and `compare` on recorded effects. Identify the causal ordering from independent evidence and report schedules that never occurred.

Return the interruption point, replay steps, control and recovery observations, and resource trend when relevant. A successful retry alone cannot rule out duplicate effects. For a repair, also supply your side of the product replay. Capture visible symptoms with matched screenshots or real-time clips.

## Skip when

Do not inject faults without safe isolation. Return pure transition questions for state-machine review. Report inconclusive lifetime measurements without guessing at a fix.
