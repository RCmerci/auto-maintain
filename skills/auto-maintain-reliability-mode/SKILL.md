---
name: auto-maintain-reliability-mode
description: Use for assigned work on recovery, idempotency and resource lifetimes.
---

# Preserve guarantees through interruptions

## Investigate

Identify a guarantee and where an interruption could break it. A lost acknowledgment after a write can duplicate effects on retry. Trace competing writers, stranded work or unreleased resources.

Inject faults only into owned, isolated test instances with synthetic data. Simulate external effects. Never disrupt shared services.

## Implement

Repair the first violated guarantee. Make repeated effects safe where retries are possible. Consider separating competing writers. Preserve cancellation and legitimate errors.

## Verify

Replay the interruption and recovery alongside an uninterrupted control. Compare durable state, effect counts, pending work and resource release. A successful retry can still duplicate effects.

For leaks, repeat the lifecycle. Sample after warmup and cleanup at consistent intervals to distinguish bounded caches from continued growth.

## Evidence

Report the interruption point, observed order, control and recovery outcomes, and any resource trend. Identify schedules you could not reproduce.
