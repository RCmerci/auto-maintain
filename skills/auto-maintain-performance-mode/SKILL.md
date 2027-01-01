---
name: auto-maintain-performance-mode
description: Use for assigned performance improvements under representative workloads.
---

# Remove a measured bottleneck

## Investigate

Choose a user operation and a correctness check. Measure baseline variation and identify the limiting work. Profile separately. Propose a worthwhile gain and acceptable tradeoffs based on noise, complexity and user impact. Agree on criteria with the leader before editing.

## Implement

Target the measured bottleneck. Consider removing redundant work. A fixed workload can isolate per-operation cost. A load sweep can expose saturation. Keep the comparison conditions and criteria stable.

## Verify

Repeat comparable runs on the parent and candidate. Control build, warmup and caches. Interleave runs if the VM load varies. Match offered work, count completions and errors, and verify outputs. Check relevant tradeoffs such as tail latency or peak memory.

For visible waits, time the operation until the result becomes usable. Keep recordings separate from timed samples.

## Evidence

Report absolute results, units, sample counts, spread, conditions and raw data paths. Explain whether the gain exceeds noise and meets the agreed criteria without omitting work.
