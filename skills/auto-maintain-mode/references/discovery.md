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

Choose questions with enough impact and evidence to justify the time. Consider neglected areas or different perspectives on the same problem. If access, fixtures or time limit the work, record the gap. No fixed count of modes or PRs is required.

## Run read-only investigations

1. Record a [planned opportunity](run-tools.md#opportunities-and-coverage) for each selected question with its signal, scope and revision. Include ratings when they help compare options.
2. Weigh the question against [time already spent](run-tools.md#discovery-time). The [worker commands](execution.md#worker-lifecycle) record each investigation interval. Dispatch a fresh Herdr VM investigator with a [role brief](worker-protocol.md#compose-the-brief), confirmed revision, private scratch and explicit stop time. Overlap independent work on separate VMs or disjoint checkouts with separate leases. Keep competing loads away from measurements.
3. Ask for concrete observations, evidence locations, limits and a proposed next action. Choose a method that can distinguish the suspected problem from other explanations. For example, replay a transition on the actual implementation or measure workload variation before optimizing.
4. Review reports and preserve portable evidence. Record coverage when an investigation finds no worthwhile change. Distinguish that outcome from failed setup or incomplete measurement. Confirm each investigation's exit and `discovery_end` even on failure.

## Select again after each cycle

- Deduplicate findings by root cause. Reclassify work when evidence changes. Choose the specialist for each assignment independently of the item's classification.
- Compare the next actionable change with the highest-value unexamined risk. Add fresh questions when evidence points to a new area, a mode remains neglected or recent work keeps returning to one subsystem. Keep ordinary bugs in the pool while exploring. Reopen completed questions only with changed evidence, assumptions or code.
- Follow the [leader's priorities](../SKILL.md#select-the-next-cycle). A serious stack regression suspends unrelated dispatch. Record it alongside the review decision, including when blocked. Reassess deferred work after addressing urgent risks.
- Record the selection and material tradeoffs. A planned question authorizes investigation only. Before implementation confirm the opportunity, current baseline, acceptance criteria and enough time for safe delivery.
- At wrap-up save the most useful evidence, coverage by area and mode, remaining risks and deferred questions with their prerequisites. Review these on the next run. Prior coverage helps avoid repetition and expires as the relevant code or assumptions change.
