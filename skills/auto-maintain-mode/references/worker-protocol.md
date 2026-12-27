# Specialist assignments

The leader reads this file and sends the relevant instructions in the kickoff. Workers on another VM need no local copy of the leader skill.

## Choose one role

| Role | Input | Checkout access | Decision returned to the leader |
| --- | --- | --- | --- |
| `investigate` | Mode, bounded area, relevant history, and time limit. A known problem is optional. | Read-only | Rank actionable candidates or explain why none qualifies. |
| `implement` | One selected outcome, baseline, edit scope, and acceptance checks | Assigned paths only | Return the change and local checks for independent verification. |
| `verify` | Frozen candidate tree ID, parent SHA, baseline, replay recipe, and checks | Read-only | Report pass, fail, or inconclusive for each criterion. Never repair. |

Choose expertise by task. A testing specialist can verify a repair made by a bugfix specialist. During [discovery](discovery.md), assign each investigator one mode, one area and a question that can be answered without editing product code. Multiple modes may investigate the same revision in parallel with private fixtures and separate outputs. Return evidence, limits, open questions and any viable candidates to the leader. No investigator selects the next mode or starts a repair.

Investigators may return multiple findings. Select one logical change per implementation cycle. If a change could ship or be reverted independently without weakening the selected outcome, give it its own cycle even when the mode matches.
Use a fresh worker identity for each task. Release investigators after reviewing their evidence. Skip investigation only with current evidence for the same baseline. Give the integration owner the [candidate tree protocol](candidate-tree.md). Tell each verifier where to find the frozen source or the approved build and how to verify its identity.

## Scope experiments explicitly

Read-only covers product logic in disposable copies as well as the integration checkout. Investigators may create fixtures and external probes. Verifiers may run independent probes. Diagnostic logging or test-only instrumentation requires explicit paths and permission in the brief, a separate disposable copy and a separate report. No instrumented result counts as the unmodified Before or After.

If a hypothesis needs a product edit, stop and return the proposed experiment to the leader for a scoped implementer. For testing work, a verifier may use a specifically assigned disposable mutant as a negative control. Record its exact mutation and expected failure separately. Never repair a candidate during verification.

## Choose verification work

Review scope and risk after freeze. When a cheap check could rule out the candidate, consider running it before expensive setup. Overlap independent review and runtime checks when early feedback is worth the cost. One verifier can cover several scenarios on the same build. Split them when expertise, isolation or independent observations justify it.

Assign project-required regressions to a suitable verifier. A shared run can cover several cases if its inputs and coverage match. Repeat a check for a reason, such as changed inputs, noisy results or an explicit project requirement. Writer checks guide the review. They cannot certify the candidate.

When a blocking finding arrives, ask what remaining work could change the diagnosis or the next repair. Continue useful probes, narrow the investigation or skip redundant launches. For active tasks, coordinate a safe stop at a checkpoint and follow [worker closeout](execution.md#worker-lifecycle). Preserve findings, incomplete cases and cleanup obligations. A rejected candidate needs no passing checklist. Never drop a required case to accept it.

## Compose the brief

Use the [worker commands](execution.md#worker-lifecycle) to preview the exact assignment and dispatch it once. The leader authors the goal, scope, exclusions, experiment permissions, acceptance checks and expected report. Review the rendered brief. Include the verified absolute paths for the checkout, private tasks, [measurement tools](verification.md), inputs and prior evidence. Give only the assigned specialist the pinned mode path. Use `baseline` for general inventory and `publish` for a separate VM worker authorized only to commit locally.

For app work, supply the [user operation](product-evidence.md#exercise-the-running-app), platform, expected build, access method, fixture, starting state, controls, actions, visible result and any relevant persisted effects. Assign `capture` only to the role responsible for the artifact. Keep authentication, private content and unrelated windows outside every capture. Verify the attachment route before edits when media is required. If a new impact appears, obtain its parent baseline and update the assignment first.

For `screenshots` or `recordings`, the brief assigns the pinned `before-after` skill to the [capture worker](product-evidence.md#capture-on-the-vm). Give the verifier the approved Before file path on its VM. When capture is `none`, report any newly discovered need for visual evidence and wait for a capture assignment before collecting it. Return any requested revisions to the responsible worker.

For a state machine simplification, require equivalent behavior by default. If a minor difference is clearly justified from the user's perspective, specify the affected action, expected change and rationale in the implementer and verifier briefs. Require equivalence elsewhere.

For repairs supply the [replay contract](product-evidence.md#hand-off-a-bug-replay) and assign the matching side of the comparison. Include relevant tests and limits. Use TLA+/TLC checks when they help establish the contract. Workers explain the meaning of results. They never change a pass criterion, approve the final change or publish. Keep the [one-operation handoff](publication.md#one-operation) separate from specialist briefs.

Pass only the relevant history. Revisit a prior finding when the code, evidence, or assumptions have changed. Return unrelated findings as separate backlog items.

## Reuse pstack

Read the assigned role's sources as needed. Resolve skill directories beside the VM's `poteto-mode` and playbooks under its `playbooks/` directory. Use the relevant local methods only. Do not initiate panels, nested workflows, commits, pushes, PRs, external messages, or skill edits. Report missing prerequisites and conflicting steps to the leader. A workflow's broader permissions never override the brief.

When a task uses `$statechart`, include permission in the brief for the skill to install its required dependencies on the assigned VM, including Java and TLC via mise. Keep models and outputs in private scratch space. Other host tool installations remain out of scope.

## Evidence ownership

A specialist's Evidence section describes the completed cycle. Copy only the applicable row into the brief. Keep each worker's artifacts separate and identify the revision and producer.

| Owner | Deliverable |
| --- | --- |
| Investigator | **Before** on the recorded parent SHA. Exercise the affected interface and retain safe reproduction steps and any required captures. Report scope, reproduction, expected and observed behavior, impact, proposed improvement, risk, cost, and verification method. For a coverage gap, include the producer trace or public contract. If nothing qualifies, report coverage and limits. |
| Implementer | Choose local checks for the change. Report what ran, gaps, changed paths, reusable inputs and remaining risks. Local results cannot substitute for independent verification. |
| Verifier | **After** on the frozen candidate. For visual comparisons, use `before-after` to produce and inspect the finished comparison. Own the detailed review of assigned behavior. Divide source review and workflow checks as needed. Independently exercise the assigned interface. For app paths, run a [verified build](candidate-tree.md#reuse-a-build) on private state. Check visible results and side effects. Report parent SHA, observed tree ID, replay steps, expected and actual outcomes, regressions, artifact paths, uncertainty, and omitted checks. Never repair. |
| Leader | Match Before and After to the same scenario and revision pair. Review scope and risk against the diff and results. Check the finished comparison against both originals. Inspect implementation details where risk or conflicting evidence warrants it. Reject gaps and discrepancies. Check that the verifier did not write any part of the change. Record [independent verification](run-tools.md#independent-verification) and the comparison in the local journal. Stage approved attachments privately on the leader. |

If investigation was skipped, reuse a matching baseline or assign a read-only baseline worker before edits. Keep executable regression recipes and their input hashes in retained evidence. The assigned verifier runs applicable earlier recipes on the current frozen tree and records any changed assumption, drift or omission. Missing required evidence blocks acceptance. A changed parent requires a new baseline. A changed candidate requires a fresh verifier and new After evidence.

## Stop conditions

- Recommend `no_change` for an adequate current result, a repeated finding with no new evidence, or a benefit too small for its cost. Lack of access or failed verification is never proof that nothing needs fixing.
- Return `deferred` when the scope or time budget cannot cover the work and verification. Return `blocked` for missing prerequisites or an unresolved decision. Preserve evidence and stop before crossing a boundary.
- The leader assigns the final outcome. Only publish a nonempty, independently verified change. Isolate rejected or inconclusive edits before reusing the checkout.
