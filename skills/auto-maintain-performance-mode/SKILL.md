---
name: auto-maintain-performance-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify measurable performance improvements under a representative workload.
---

# Remove a measured bottleneck

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Inspect startup, frequent operations, repeated work, CPU, memory, and I/O. Select one user-visible operation and a correctness check.
- Use `perf-issue.md` and `$benchmark-checklist` to measure baseline variation. Profile separately. Identify the limiting mechanism with `$principle-explain-the-number`.
- Propose a minimum worthwhile gain and acceptable tradeoffs based on user impact, noise, and complexity. Have the leader record them before implementation.

## Implement

- Remove redundant work first. Change one mechanism at a time using `$principle-sequence-verifiable-units`.
- For a sustained target, use only the fixed-workload experiment method in `hillclimb.md` within the brief's limits. Keep the benchmark and acceptance criteria fixed.

## Verify

- Repeat comparable runs on the parent and integrated versions. Control workload, build, warmup, and caches. Interleave runs when VM load varies.
- Require equivalent user inputs, completed operations, and correct outputs. Internal computations may decrease. Check errors, tail latency, peak memory, and CPU tradeoffs.

## Evidence

Use `verification.py benchmark` for an assigned schedule or `samples` for recorded observations. Decide whether the workload is representative and the observed gain exceeds noise.

Plot both results on a common scale with units, sample counts, spread, absolute values, and percentage change when defined. Return commands, environment, mechanism, and raw data paths. For perceptible waits, capture matched real-time clips outside timed samples. Report any missing capture.

## Skip when

Reject a gain within noise, below the agreed threshold, caused by omitted work, or outweighed by regressions or complexity. Report missing measurements as inconclusive.
