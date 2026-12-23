# Multi-mode discovery

A discovery cycle answers bounded questions on one confirmed revision. The leader owns prioritization. Each investigator uses a single pinned specialist, follows its investigation and skip rules and returns evidence without editing the product. Discovery never publishes.

## Choose the questions

Start with repository structure, real user operations, recent changes, known failures and coverage from any available local journals for this repository and branch. Name concrete areas such as editor input, search or worker startup. Use stable area names across runs. Separate the area from the mode. Reviewing cancellation in an editor and measuring input latency cover different modes in one area.

Consider the following signals even when the backlog already contains bugs. Pick questions that could change what ships or how the project is maintained.

| Mode | Signal | Example investigation |
| --- | --- | --- |
| state-machine | Flags, retries, cancellation or overlapping events | Identify the state owner and guards. Trace whether late completion after cancellation can restore a stale result. |
| performance | Startup, repeated work, large inputs or latency-sensitive interactions | Choose a representative workload, measure variation with correct results, then profile the limiting operation separately. |
| reliability | Interrupted writes, reconnects or resource ownership | In an owned fixture, compare retry after interruption with uninterrupted completion. Count durable effects and surviving resources. |
| architecture | Multiple owners or high change impact | Trace one change through callers and writers. Which dependency or ownership boundary forces unrelated edits? |
| simplify | Repeated rules, wrappers or obsolete paths | Find the smallest removable concept and trace indirect users before recommending deletion. |
| testing | A critical contract with weak assertions | Trace a real producer and consumer. Which incorrect result could still pass? |
| dependencies | A package with unclear use or a blocked build | Map direct and generated consumers and check a clean install path. |
| dx | Repeated setup, build or diagnosis friction | Replay a contributor task from a clean checkout and locate the avoidable step. |
| docs | Unclear or changed user workflow | Execute a documented procedure and compare its instructions with the observed behavior. |
| bugfix | A broken contract or reported failure | Reproduce the smallest failure and a neighboring successful case. |

When the repository has interacting lifecycles and measurable hot paths, include both state-machine and performance in the initial plan. Look beyond the module with the easiest reproducer. Add other modes based on repository signals. If a review lacks a safe fixture, prerequisite or sufficient time, name the gap and select another feasible question. No fixed count of modes or PRs is required.

## Run read-only investigations

1. Record a [planned opportunity](run-tools.md#opportunities-and-coverage) for each selected question with its signal, scope, estimated cost and revision. Rate impact, confidence and cost for comparison within the same priority. Mark time-sensitive or resource-intensive checks. Keep part of the exploration budget for later decisions.
2. Check the [remaining discovery time](run-tools.md#discovery-time) before each investigation. The [worker commands](execution.md#worker-lifecycle) record the start and end. Dispatch fresh Herdr VM investigators with the [role brief](worker-protocol.md#compose-the-brief). Give separate tasks the same parent SHA, private scratch and explicit stop times. Run independent investigations concurrently when capacity permits. Serialize competing loads and isolate performance measurements from builds and other noisy work. Keep discovery separate from writers.
3. Require a method, concrete observations, limits, artifact locations and a proposed next action. For state-machine work capture states, transitions, guards and the shortest reachable trace, or the bounds checked. Reproduce a suspected violation in the actual implementation. For performance retain the workload, correctness check, baseline samples and variability. A proposed optimization needs a likely mechanism and a minimum worthwhile gain agreed before editing.
4. Review the reports, record dispositions and retain portable evidence. A sound investigation that finds no worthwhile change earns coverage. Failed setup, speculation or an incomplete measurement leaves a gap. Close every task and confirm its exit and `discovery_end` even on failure. Check active intervals and elapsed time before moving to another cycle.

## Select again after each cycle

- Deduplicate the same root cause across reports. Choose the mode whose evidence best demonstrates the outcome. Keep a transition failure under state-machine and a measured bottleneck under performance even when either could be described as a bug. Use the specialist's implementation and verification requirements.
- Compare the next actionable change with the highest-value unexamined risk. Add fresh questions when evidence points to a new area, a mode remains neglected or recent work keeps returning to one subsystem. Keep ordinary bugs in the pool while exploring. Reopen completed questions only with changed evidence, assumptions or code.
- Follow the [leader's priorities](../SKILL.md#select-the-next-cycle). A serious regression in the stack suspends unrelated dispatch. Record it as a regression opportunity alongside the review decision, including when blocked. After addressing urgent work, resume the strongest deferred investigation that fits. Limit new questions to the remaining exploration budget unless fresh evidence justifies reallocating time.
- Record the selection, best alternative, rationale and budget tradeoff in the journal for this cycle. A planned question authorizes investigation only. Before implementation confirm a real opportunity, a current baseline, acceptance criteria, verification cost and enough time to finish safely.
- At wrap-up save the most useful evidence, coverage by area and mode, remaining risks and deferred questions with their prerequisites. Review these on the next run. Prior coverage helps avoid repetition and expires as the relevant code or assumptions change.
