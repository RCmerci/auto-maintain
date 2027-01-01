# Choose a maintenance question

Start with a real operation, a reported failure, recent changes or a gap in earlier runs. Use a stable area name for each module. Compare the value of resolving a known issue with what another investigation could uncover.

## Select a mode

Choose expertise for the question at hand. The investigator, writer and verifier can use different modes. Use the following examples when useful.

| Mode | Signal | Example investigation |
| --- | --- | --- |
| [state-machine](../../auto-maintain-state-machine-mode/SKILL.md) | Flags, retries, cancellation or overlapping events | Identify the state owner and guards. Trace whether late completion after cancellation can restore a stale result. |
| [performance](../../auto-maintain-performance-mode/SKILL.md) | Startup, repeated work, large inputs or latency-sensitive interactions | Choose a representative workload, measure variation with correct results, then profile the limiting operation separately. |
| [reliability](../../auto-maintain-reliability-mode/SKILL.md) | Interrupted writes, reconnects or resource ownership | In an owned fixture, compare retry after interruption with uninterrupted completion. Count durable effects and surviving resources. |
| [architecture](../../auto-maintain-architecture-mode/SKILL.md) | Multiple owners or high change impact | Trace one change through callers and writers. Which dependency or ownership boundary forces unrelated edits? |
| [simplify](../../auto-maintain-simplify-mode/SKILL.md) | Repeated rules, wrappers or obsolete paths | Find the smallest removable concept and trace indirect users before recommending deletion. |
| [testing](../../auto-maintain-testing-mode/SKILL.md) | A critical contract with weak assertions | Trace a real producer and consumer. Which incorrect result could still pass? |
| [dependencies](../../auto-maintain-dependencies-mode/SKILL.md) | A package with unclear use or a blocked build | Map direct and generated consumers and check a clean install path. |
| [dx](../../auto-maintain-dx-mode/SKILL.md) | Repeated setup, build or diagnosis friction | Replay a contributor task from a clean checkout and locate the avoidable step. |
| [docs](../../auto-maintain-docs-mode/SKILL.md) | Unclear or changed user workflow | Execute a documented procedure and compare its instructions with the observed behavior. |
| [bugfix](../../auto-maintain-bugfix-mode/SKILL.md) | A broken contract or reported failure | Reproduce the smallest failure and a neighboring successful case. |

## Resolve overlaps

- A canceled job appears as complete. Choose `state-machine` for an invalid transition, `reliability` for duplicate effects after restart, or `bugfix` for an incorrect status label. Use the same visible symptom to assess both revisions.
- A setup command fails. Use `docs` for incorrect instructions, `dx` for a broken project command, or `dependencies` for a demonstrated package incompatibility.

Keep necessary tests, documentation, and caller updates with the original change when in scope. Queue independent findings. No scenario requires running all the listed modes.

If fixes cluster in one module or successive implementations fail, reconsider the shared assumption. Consider `architecture` for split ownership, `simplify` for duplicated decisions and `state-machine` for ordering problems. Stay with the current mode when it still explains the evidence.

## Investigate

Record the [question and revision](run-tools.md#opportunities-and-coverage). Give a [read-only investigator](worker-protocol.md) enough context to distinguish competing explanations. Separate competing workloads when measuring. Close a supported negative result as `no_change`. Mark an incomplete investigation as blocked or deferred and record what would let it proceed.

Return to [cycle selection](../SKILL.md#select-the-next-cycle) with the observations. Group findings by cause and recheck any affected assumptions after the tip changes.
