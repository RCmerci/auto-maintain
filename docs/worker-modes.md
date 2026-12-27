# Maintenance worker modes

The [leader](../skills/auto-maintain-mode/SKILL.md) selects expertise for each task in [discovery](../skills/auto-maintain-mode/references/discovery.md), implementation and verification. Each specialist adds domain guidance to a fresh VM worker's `$poteto-mode` brief. Read only the selected mode and its relevant pstack sources.

Specialists make domain judgments and return evidence. The leader decides priority, scope, acceptance and publication. Use the [measurement commands](../skills/auto-maintain-mode/references/verification.md) only for explicit inputs, reproducible checks and artifact inventories. The leader supplies absolute helper paths because specialist workspaces contain only the pinned skills.

## Select a mode

| Mode | Choose it when | Reuse from pstack | Example evidence |
| --- | --- | --- | --- |
| [docs](../skills/auto-maintain-docs-mode/SKILL.md) | A reader encounters missing, stale, repetitive, or confusing guidance | Technical Writing, Unslop | Corrected claim and tested example |
| [state-machine](../skills/auto-maintain-state-machine-mode/SKILL.md) | A lifecycle has overlapping events, guards or progress guarantees | Investigation, Model the Domain, formal verification drift checks | Relevant transitions, replay and check limits |
| [bugfix](../skills/auto-maintain-bugfix-mode/SKILL.md) | An established behavior fails | Bug fix, Fix Root Causes, TDD when practical | Same trigger and correctness criterion on both revisions. User-perceptible app fixes require a finished `before-after` comparison in the PR body. Keep the full reference comparison for differential replays. |
| [simplify](../skills/auto-maintain-simplify-mode/SKILL.md) | An extra concept complicates one operation | Refactoring, Subtract Before You Add, Minimize Reader Load | Removed concept and equivalent behavior, with any [minor state machine difference](../skills/auto-maintain-simplify-mode/references/state-machines.md#implement) justified from the user’s perspective |
| [architecture](../skills/auto-maintain-architecture-mode/SKILL.md) | Ownership or dependency direction must change | Architect, Boundary Discipline, Refactoring | Ownership changes and consumer behavior |
| [testing](../skills/auto-maintain-testing-mode/SKILL.md) | A check misses regressions, duplicates coverage, or fails intermittently | Test Behavior Not Implementation, Prove It Works | Producer trace or public contract for a coverage gap, discriminating example or reproduced flake |
| [performance](../skills/auto-maintain-performance-mode/SKILL.md) | A frequent or costly operation has a representative workload to measure | Perf issue, Benchmark Checklist, Hillclimb measurement loop | Comparable measurements, equivalent outputs and clips for visible app waits |
| [dependencies](../skills/auto-maintain-dependencies-mode/SKILL.md) | A specific package is unnecessary or blocks a consumer | Blast Radius, Subtract Before You Add | Dependency graph change, project-native install, working consumer |
| [dx](../skills/auto-maintain-dx-mode/SKILL.md) | Developers or agents face reproducible workflow friction | Encode Lessons in Structure, Correct | Affected workflow, command output, failure diagnostic |
| [reliability](../skills/auto-maintain-reliability-mode/SKILL.md) | Crashes, concurrency, or shutdown risk duplicate effects, lost state, or leaks | Make Operations Idempotent, Runtime forensics | Fault point, replay, durable state, effect counts |

In any mode, apply the [product evidence protocol](../skills/auto-maintain-mode/references/product-evidence.md) to every code change in addition to the evidence above. Assign visual evidence to VM workers using `before-after` before edits. Keep the originals private.

## Assign a specialist

Follow the [worker protocol](../skills/auto-maintain-mode/references/worker-protocol.md). A specialist receives one role in one mode. The publisher has a separate role with no specialist mode. Choose one independently reviewable outcome per implementation cycle. The [leader assembles the evidence](../skills/auto-maintain-mode/references/worker-protocol.md#evidence-ownership) from separate role reports.

| Role | Example assignment for the same lifecycle |
| --- | --- |
| `investigate` | Review session cancellation and delayed callbacks. Return a reachable event trace or the boundaries checked. Leave the checkout untouched. |
| `implement` | Repair the confirmed transition from canceled to complete. Add the reproducing sequence within the assigned session and test paths. |
| `verify` | Replay that sequence on the [frozen candidate tree](../skills/auto-maintain-mode/references/candidate-tree.md). Check ordinary completion and cancellation independently. Report failures without editing. |

A hypothetical model violation needs a real replay before repair. When no violation survives investigation, record the checked paths and close the cycle without a PR.

## Resolve overlaps

- A canceled job appears as complete. Choose `state-machine` for an invalid transition, `reliability` for duplicate effects after restart, or `bugfix` for an incorrect status label. Use the same visible symptom to assess both revisions.
- A setup command fails. Use `docs` for incorrect instructions, `dx` for a broken project command, or `dependencies` for a demonstrated package incompatibility.

Keep necessary tests, documentation, and caller updates with the original change when in scope. Queue independent findings. No scenario requires running all the listed modes.
