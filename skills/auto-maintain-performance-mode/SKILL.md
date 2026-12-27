---
name: auto-maintain-performance-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify measurable performance improvements under a representative workload.
---

# Remove a measured bottleneck

## Investigate

- Inspect startup, frequent operations, repeated work, CPU, memory, and I/O. Select a representative operation and a correctness check.
- Use `perf-issue.md` and `$benchmark-checklist` to measure baseline variation. Profile separately. Identify the limiting mechanism with `$principle-explain-the-number`.
- Propose a minimum worthwhile gain and acceptable tradeoffs based on user impact, noise, and complexity. Have the leader record them before implementation.

## Implement

- Remove redundant work first. Change one mechanism at a time using `$principle-sequence-verifiable-units`.
- Choose a workload that exposes the bottleneck. A fixed workload can isolate per-operation cost. A load sweep can expose saturation. Keep comparison conditions and acceptance criteria stable across revisions.

## Verify

- Repeat comparable runs on the parent and integrated versions. Control workload, build, warmup, and caches. Interleave runs when VM load varies.
- Match offered work, count completed operations and check outputs for correctness. Internal computations may decrease. Check errors, tail latency, peak memory, and CPU tradeoffs.

## Evidence

Use `verification.py benchmark` for an assigned schedule or `samples` for recorded observations. Decide whether the workload is representative and the observed gain exceeds noise.

Report units, sample counts, spread and absolute results. Plot matched series on a common scale when useful. Return commands, environment, mechanism, and raw data paths. For perceptible app waits, identify the input and the point when the result becomes usable. Keep assigned `before-after` recordings separate from timed samples.

## Skip when

Reject a gain within noise, below the agreed threshold, caused by omitted work, or outweighed by regressions or complexity. Report missing measurements as inconclusive.
