---
name: auto-maintain-mode
description: Lead a time-boxed repository maintenance run when the user requests autonomous upkeep for a duration. Coordinate isolated Herdr VM workers, record cycles in Logseq, and publish verified changes as stacked GitHub PRs.
---

# auto-maintain-mode

Run `$auto-maintain-mode 5hours` in the target repo. Duration is the only required input.
Lead the run in the current chat. Each cycle with verified changes contributes one GitHub PR to a single stack for that run.
Confirm the target repo from the working directory. Start only on a maintenance request with a positive duration. Honor explicit limits on publication.
Before dispatch, announce the repo, deadline, worker plan, and PR policy. Report missing dependencies without substituting local workers.

## Principles

1. Long-lived leader, short-lived workers.
2. Evidence-driven maintenance. Demonstrate the problem and the improvement.
3. One mode at a time.
4. Prefer subtraction. Update callers and remove obsolete paths without compatibility layers.
5. Know when to stop.
6. Preserve product intent. Get approval before expanding scope or changing direction.
7. Fix root causes.
8. Leave a verified baseline.
9. Avoid churn. Revisit decisions only with new evidence.
10. Compound knowledge across cycles and runs.
11. Keep changes small, independently reviewable, and reversible.
12. Minimize future maintenance.

## Invariants

1. Never carry unverified changes into the next cycle.
2. Never start a cycle until every worker from the previous cycle has exited.
3. Never retry a failed approach without new evidence or a revised hypothesis.

## Time budget

- Convert the requested duration (`30m`, `1h30m`, `5hours`) to one absolute deadline. Reserve the final 10% (up to 30 minutes) for verification and wrap-up.
- Check time before dispatch and after waits. Bound waits by the nearest worker, wrap-up, or run deadline. Budget for execution, verification, publication, and recovery before wrap-up.
- On user stop or expiry, halt dispatch and stop writers. Limit remaining work to safe cleanup, reflection, and reporting. Disclose overruns.

## Discovery and mode selection

- Check Herdr, VM skills, GitHub access, and Logseq first. Use the isolated checkout below, lock it for this run, and read project rules and relevant memory.
- Assign a unique branch-safe run ID. Open the first cycle page before read-only discovery on the target branch. Record baseline checks. Never start another run on a locked checkout.
- Treat pre-existing failures as candidates. Prioritize data loss, regressions, and broken workflows, then weigh impact, evidence, risk, and time.
- When candidates run out, time-box one fresh question if available. Confirm all discovery workers have exited before selecting a mode.
- Select one installed mode per improvement cycle. If a needed skill is missing, skip that candidate. Stop and report the gap when no applicable skill remains.
- Reassess after repeated low-yield cycles and stop when no worthwhile work remains.
- Modes include `ui-ux`, `docs`, `state-machine`, `bugfix`, `feature`, `simplify`, `architecture`, `testing`, `performance`, `dependencies`, `dx`, and `reliability`.

## Maintenance cycle

1. **Prepare.** Verify the stack tip and branch from it before edits. Record a recoverable checkpoint of HEAD, index, working changes, and relevant untracked files.
2. **Execute.** Delegate one outcome per worker. Parallelize independent tasks, serialize overlapping writes, and assign an integration owner.
3. **Verify.** Inspect the diff. Have a fresh VM worker test the integrated result against acceptance criteria and baseline failures.
4. **Publish or recover.** Follow the stack protocol below. On failure or interruption, stop writers and isolate unverified edits. Halt if recovery cannot be verified.
5. **Record.** Save the rationale, checkpoint location, changes, evidence, and outcome (`verified`, `no_change`, `rejected`, `deferred`, or `blocked`). Deduplicate backlog items.
6. **Release.** Even on failure, release all cycle workers, confirm exits, and record cleanup.

## GitHub PR stack

- Confirm the GitHub repo and publishing access. Use the default branch unless specified. Record its name and SHA as the initial tip.
- Use a clean, isolated VM checkout. Never include unrelated commits or user edits. Give each changing cycle a branch named `auto-maintain/<run-id>/<cycle-num>`.
- The first PR targets the original branch. Each subsequent PR targets the preceding PR's head branch and starts from its recorded head SHA.
- Skip empty, rejected, deferred, or unverified changes. Keep the last confirmed tip. A run with no verified changes creates no PRs.
- After review, authorize one fresh VM publisher to commit only the verified diff, push its cycle branch, and open one ready-for-review PR. Never force-push, merge, or deploy.
- Include the rationale, verification evidence, and parent PR link when applicable. Verify the GitHub base, head SHA, and diff before advancing the tip.
- Before publication, record the base branch and SHA, intended head branch, and verified Git tree ID in Logseq. Save the resulting commit SHA, PR URL, and status.
- On retry, inspect local commits, remote refs, and existing PRs for this branch pair. Reuse a matching PR or finish a partial publication without repeating completed steps.
- If publication fails or the parent changes unexpectedly, preserve the work and pause new cycles until reconciled. Never duplicate a PR or silently change its base.

## Workers

Use `$herdr-leader-mode` for all VM delegation, including integration, testing, and publication. Start fresh for every independent task.
Extend each `$poteto-mode` kickoff with these constraints, overriding broader playbook permissions.

- Discovery and baseline workers are read-only and need no specialist skill. For the selected mode, add `Use $auto-maintain-<mode>-mode from <absolute-vm-skill-path>/SKILL.md.`
- Replace placeholders with verified VM paths and the selected mode. Specify allowed paths, acceptance checks, and an absolute stop time. Return evidence, risks, blockers, and unrelated findings.
- Prohibit further delegation and destructive operations. Only the designated publisher may commit, push, or open a PR within the cycle scope. Prohibit all other external writes.
- Forbid changes to governing skills, permissions, acceptance criteria, deadlines, or maintenance records.

## Memory and recovery

- Only the leader writes memory. Select `Lambda RTC` explicitly in every `$logseq-cli` operation.
- Before selection, review recent cycles for this repo, open backlog items, relevant decisions, and module failures. Revalidate against current code. Expand history only as needed.
- Create one page per cycle before dispatch, including discovery and no-change cycles. Use structured child blocks. Serialize allocation and creation across the graph.
- Start at `[[maintain-cycle-0001]]` or increment the highest `maintain-cycle-<num>` suffix, padding to at least four digits. Verify ownership before writing.
- Store run ID, repo, branch, checkout, HEAD, start, deadline, and baseline under `Context`. Track each worker's VM, pane, name, and task ID.
- Resume the original page and deadline by run and cycle ID. Reconcile checkout, checkpoint, worker inventory, transcripts, and uncertain writes before retrying.
- Pause dispatch when ownership or exit is uncertain. Never duplicate active work or stop unrelated agents.

## Finish and reflect

- During planned wrap-up, verify the final checkout. Confirm all run-owned workers have exited before unlocking it.
- Check the GitHub stack from the original base to the final head. Report linked PRs in merge order, check status, and any unpublished work. Do not open an aggregate PR.
- Run `$reflect` once before finishing, including early stops. Review the transcript and cycle pages. Leave skill edits pending approval.
- Save and verify the findings under `Run reflection` on the last cycle page of this run. Include highest-value work, wasted effort, and next priorities.
- Report elapsed time, verified improvements, evidence, Git status, deferred work, and stop reason. Link cycle pages and disclose incomplete checks, cleanup, or unsaved findings.
