# Specialist assignments

The leader reads this file and sends the relevant instructions in the kickoff. Workers on another VM need no local copy of the leader skill.

Assign one role per worker. Use `baseline` for inventory and `publish` for the separate VM publisher. For `investigate`, `implement` and `verify`, choose a [specialist](discovery.md#select-a-mode) and give the worker its [share of the evidence](#evidence-ownership).

## Enforce tool permissions

Use a private VM account with a trusted pi installation, shell and extensions. Keep credentials and unrelated code off that VM. Deploy the reviewed helpers to the run's `tools/` directory before preparing the workspace. Inspect the project files and approve only that workspace for pi. The preparation script links `.pi/extensions/worker-guard.js` to the deployed guard. The leader passes `AM_WORKER_POLICY` to pi at launch with `hc run --bg --on`. Before sending the brief with `hc send`, the leader checks the visible pi marker against the assignment and guard digest using `hc read --lines 0`. A missing or incorrect marker stops dispatch. Reconcile the terminal and fix the installation or move to another verified VM. Never send a manual kickoff around the check.

- Use absolute paths with `read`, `ls` and `grep`. Read only the assigned checkout, task, skills and retained evidence of declared `uses`. Do not follow links.
- Use `write` and `edit` under the task's `work/probes/` and `evidence/reports/`. Only implementers may also edit assigned product paths. Stop all edits before calling `am-run freeze` separately. The resulting `evidence/freeze/` closes product edits for this task.
- A publisher cannot edit files or run recipes. Its only bash call is `am-run commit` with a [leader-supplied permit](publication.md#one-operation). The leader handles resource release and external actions.
- All other bash calls must exactly match an assigned `am-run NAME`. The guard replaces that label with a fixed invocation of the VM dispatcher. Arguments, pipes, redirection and arbitrary tools are blocked. Report missing operations to the leader.

The guard governs pi tool calls. It cannot confine programs launched by a recipe, build script, Git hook or test. Use a disposable VM with appropriate filesystem and network isolation for untrusted code. Review each recipe and its inputs before granting it. Never grant a generic shell, interpreter, package runner with worker-controlled arguments or execution of a worker-writable script.

## Scope experiments explicitly

Read-only covers product logic in disposable copies as well as the integration checkout. Investigators may create fixtures and external probes. Verifiers may run independent probes. Diagnostic logging or test-only instrumentation requires explicit paths and permission in the brief, a separate disposable copy and a separate report. No instrumented result counts as the unmodified Before or After.

If a hypothesis needs a product edit, stop and return the proposed experiment to the leader for a scoped implementer. For testing work, a verifier may use a specifically assigned disposable mutant as a negative control. Record its exact mutation and expected failure separately. Never repair a candidate during verification.

## Choose verification work

Review scope and risk after freeze. When a cheap check could rule out the candidate, consider running it before expensive setup. Overlap independent review and runtime checks when early feedback is worth the cost. One verifier can cover several scenarios on the same build. Split them when expertise, isolation or independent observations justify it.

Assign project-required regressions to a suitable verifier. A shared run can cover several cases if its inputs and coverage match. Repeat a check for a reason, such as changed inputs, noisy results or an explicit project requirement. Writer checks guide the review. They cannot certify the candidate.

When a blocking finding arrives, ask what remaining work could change the diagnosis or the next repair. Continue useful probes, narrow the investigation or skip redundant launches. For active tasks, coordinate a safe stop at a checkpoint and follow [worker closeout](execution.md#worker-lifecycle). Preserve findings, incomplete cases and cleanup obligations. A rejected candidate needs no passing checklist. Never drop a required case to accept it.

## Compose the brief

Use the [worker commands](execution.md#worker-lifecycle) to preview the exact assignment and dispatch it once. The leader authors the goal, scope, exclusions, experiment permissions, acceptance checks and expected report. Review the rendered brief. Include the verified absolute paths for the checkout, private tasks, [measurement tools](verification.md), inputs and prior evidence. Give only the assigned specialist the pinned mode path.

For app work, supply the [user operation](product-evidence.md#exercise-the-running-app), platform, expected build, access method, fixture, starting state, controls, actions, visible result and any relevant persisted effects. Assign `capture` only to the role responsible for the artifact. Keep authentication, private content and unrelated windows outside every capture. Verify the attachment route before edits when media is required. If a new impact appears, obtain its parent baseline and update the assignment first.

For `screenshots` or `recordings`, the brief assigns the pinned `before-after` skill to the [capture worker](product-evidence.md#capture-on-the-vm). Give the verifier the approved Before file path on its VM. When capture is `none`, report any newly discovered need for visual evidence and wait for a capture assignment before collecting it. Return any requested revisions to the responsible worker.

For a state machine simplification, require equivalent behavior by default. If a minor difference is clearly justified from the user's perspective, specify the affected action, expected change and rationale in the implementer and verifier briefs. Require equivalence elsewhere.

For repairs supply the [replay contract](product-evidence.md#hand-off-a-bug-replay) and assign the matching side of the comparison. Include relevant tests and limits. Use TLA+/TLC checks when they help establish the contract. Workers explain the meaning of results. They never change a pass criterion, approve the final change or publish. Keep the [one-operation handoff](publication.md#one-operation) separate from specialist briefs.

Pass only the relevant history. Revisit a prior finding when the code, evidence, or assumptions have changed. Return unrelated findings as separate backlog items.

## Reuse pstack

Read the assigned role's sources as needed. Resolve skill directories beside the VM's `poteto-mode` and playbooks under its `playbooks/` directory. Use the relevant local methods only. Do not initiate panels, nested workflows, commits, pushes, PRs, external messages, or skill edits. Report missing prerequisites and conflicting steps to the leader. A workflow's broader permissions never override the brief.

When a task uses `$statechart`, assign a reviewed setup recipe for required dependencies on the VM, including Java and TLC via mise. Keep models and outputs in private scratch space. Other host tool installations remain out of scope.

## Evidence ownership

Keep each worker's artifacts separate and identify the revision and producer.

| Owner | Deliverable |
| --- | --- |
| Investigator | Inspect the parent read-only. Report scope, observations, limits, likely cause and any required Before capture. |
| Implementer | Edit assigned paths only. Return changed paths, local checks, reusable inputs and remaining risks. |
| Verifier | Exercise the affected interface on the frozen tree without edits. Report the parent, tree, steps, expected and observed results, gaps and a verdict for each case. Supply any required After capture and comparison. |
| Leader | Review the diff and evidence. Match scenarios and revisions, compare the finished media with the originals and resolve discrepancies before [acceptance](run-tools.md#independent-verification). |
