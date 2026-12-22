# Specialist assignments

The leader reads this file and sends the relevant instructions in the kickoff. Workers on another VM need no local copy of the leader skill.

## Choose one role

| Role | Input | Checkout access | Decision returned to the leader |
| --- | --- | --- | --- |
| `investigate` | Mode, bounded area, relevant history, and time limit. A known problem is optional. | Read-only | Rank actionable candidates or explain why none qualifies. |
| `implement` | One selected outcome, baseline, edit scope, and acceptance checks | Assigned paths only | Return the change and local checks for independent verification. |
| `verify` | Frozen candidate tree ID, parent SHA, baseline, replay recipe, and checks | Read-only | Report pass, fail, or inconclusive for each criterion. Never repair. |

During [discovery](discovery.md), assign each investigator one mode, one area and a question that can be answered without editing product code. Multiple modes may investigate the same revision in parallel with private fixtures and separate outputs. Return evidence, limits, open questions and any viable candidates to the leader. No investigator selects the next mode or starts a repair.

Investigators may return multiple findings. Select one logical change per implementation cycle. If a change could ship or be reverted independently without weakening the selected outcome, give it its own cycle even when the mode matches.
Start fresh for each task. Release investigators after reviewing their evidence. Skip investigation only with current evidence for the same baseline. Give the integration owner the [candidate tree protocol](candidate-tree.md) and each verifier the materialization and identity checks.

## Scope experiments explicitly

Read-only covers product logic in disposable copies as well as the integration checkout. Investigators may create fixtures and external probes. Verifiers may run independent probes. Diagnostic logging or test-only instrumentation requires explicit paths and permission in the brief, a separate disposable copy and a separate report. No instrumented result counts as the unmodified Before or After.

If a hypothesis needs a product edit, stop and return the proposed experiment to the leader for a scoped implementer. For testing work, a verifier may use a specifically assigned disposable mutant as a negative control. Record its exact mutation and expected failure separately. Never repair a candidate during verification.

## Compose the brief

Retain Herdr's VM-only instructions. Use the [verified pi workspace](../SKILL.md#worker-skills) for this VM and run. Expand the path below to an absolute path containing the recorded SHA. Confirm the selected skill belongs to that snapshot. Give each worker separate scratch outside the checkout and workspace. Pass prior artifacts by readable paths, including across VMs.

Fill in the specialist's evidence requirements for the assigned role. In every mode, copy the [real app requirements](product-evidence.md#exercise-the-running-app) directly into the brief for every code change. Include the relevant additional evidence for the claim. The leader supplies these requirements even when the pinned specialist omits them. For every change, classify user impact and justify a negative verdict. For repairs, include the [replay instructions](product-evidence.md#hand-off-a-bug-replay) and assign paired app screenshots or recordings for every user-perceptible symptom. Confirm the authorized PR media route before editing. If investigation reveals a new impact, update the brief and obtain the matching baseline before implementation.

```text
Read <absolute pi workspace>/.pi/skills/auto-maintain-<mode>-mode/SKILL.md directly. Use only that copy. Report its path and stop if it is unavailable.
Work in <absolute target checkout or verifier scratch>. Read the applicable project instructions there before starting.
Role: <investigate | implement | verify>. Follow only that section and the applicable skip rules. Produce only your assigned share of the cycle evidence.
Goal and scope: <mode, area, bounded question or outcome, checkout, revision, relevant history, exclusions>.
Writes: <assigned paths or none>. Experiments: <authorized test-only changes and separate paths or none>.
Scratch: <managed work and retained evidence directories>. Tools: <absolute paths, isolation instructions and cleanup checks>. Stop by <absolute time>.
App: <user impact and rationale, platform, exact build, authorized data source, test login route if needed, user entry point, actions, expected visible result, state check, captures and role>. Use the real app and prefer authorized real data. Check secrets for a test account when needed. Keep credentials and private content out of evidence. Explain synthetic inputs, observed outcomes and gaps. Missing or failed app checks block acceptance.
Acceptance: <tests, applicable TLA+/TLC checks, code review, invariants, controls, inputs, baseline, prior replays, artifact locations and required evidence>.
Report: <role-specific evidence, assigned revision, results, and gaps>. Never claim another role’s observations as your own.
Read only relevant pstack sources. Use their local methods within this role. Return requests for panels, other modes, and unrelated work to the leader.
Keep all work on this VM. Use only the authorized test login and data operations in the brief. No destructive actions, other external writes, or changes to permissions, scope, deadlines, acceptance criteria, or maintenance records.
These limits override broader playbook permissions. Never delegate, commit, publish, change host tooling, edit skills, change roles or modes, or expand scope.
Use no_change for no worthwhile change, deferred for insufficient time or scope, and blocked for missing prerequisites. Never pass an unverified result.
Investigators and verifiers must not edit the integration checkout. Use scratch for outputs or disposable copies. Report failures without fixing them.
```

Pass only the relevant history. Revisit a prior finding when the code, evidence, or assumptions have changed. Return unrelated findings as separate backlog items.

## Reuse pstack

Read the assigned role's sources as needed. Resolve skill directories beside the VM's `poteto-mode` and playbooks under its `playbooks/` directory. Use the relevant local methods only. Do not initiate panels, nested workflows, commits, pushes, PRs, external messages, host tool installations, or skill edits. Report missing prerequisites and conflicting steps to the leader. A workflow's broader permissions never override the brief.

## Evidence ownership

A specialist's Evidence section describes the completed cycle. Copy only the applicable row into the brief. Keep each worker's artifacts separate and identify the revision and producer.

| Owner | Deliverable |
| --- | --- |
| Investigator | **Before** on the recorded parent SHA. Operate the running app and retain safe reproduction steps and captures. Report scope, reproduction, expected and observed behavior, impact, proposed improvement, risk, cost, and verification method. For a coverage gap, include the producer trace or public contract. If nothing qualifies, report coverage and limits. |
| Implementer | Changes, affected paths, local checks and results, artifacts, remaining risks, and unfinished work. Local results cannot substitute for independent verification. |
| Verifier | **After** on the frozen candidate. Independently build and repeat each operation in the running app. Check visible results and side effects. Report parent SHA, observed tree ID, replay steps, expected and actual outcomes, regressions, artifact paths, uncertainty, and omitted checks. Never repair. |
| Leader | Match Before and After to the same scenario and revision pair. Inspect the actual app captures first, then review the diff, tests, applicable model checks and other specialist evidence. Reject gaps and discrepancies. Check that the verifier did not write any part of the change. Record [independent verification](run-tools.md#independent-verification) in the journal, store the comparison in Logseq and pass only approved evidence to the publisher. |

If investigation was skipped, reuse a matching baseline or assign a read-only baseline worker before edits. Keep executable regression recipes and their input hashes in retained evidence. The verifier runs applicable earlier recipes on the current frozen tree and records any changed assumption, drift or omission. Missing required evidence blocks acceptance. A changed parent requires a new baseline. A changed candidate requires a fresh verifier and new After evidence.

## Stop conditions

- Recommend `no_change` for an adequate current result, a repeated finding with no new evidence, or a benefit too small for its cost. Lack of access or failed verification is never proof that nothing needs fixing.
- Return `deferred` when the scope or time budget cannot cover the work and verification. Return `blocked` for missing prerequisites or an unresolved decision. Preserve evidence and stop before crossing a boundary.
- The leader assigns the final outcome. Only publish a nonempty, independently verified change. Isolate rejected or inconclusive edits before starting another cycle.
