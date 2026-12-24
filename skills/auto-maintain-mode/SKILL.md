---
name: auto-maintain-mode
description: Lead a time-boxed repository maintenance run when the user requests autonomous upkeep for a duration. Coordinate proactive reviews across maintenance modes on Herdr VMs, exercise each code change in the running app, record coverage locally and publish verified changes as stacked GitHub PRs.
---

# auto-maintain-mode

Run `$auto-maintain-mode <duration> [repo-url]` only on a maintenance request with a positive duration. Honor explicit limits on publication.
Lead the run in the local Codex chat. Use pi workers on a verified Herdr VM. Each cycle with verified changes contributes one GitHub PR to a single stack for that run.
Before dispatch, announce the repo, deadline, worker plan, and PR policy. Report missing dependencies without substituting local workers.

## Decision boundary

The leader interprets the user’s authorization and decides scope, mode, priority, experiments, evidence sufficiency, privacy, acceptance, retries and when to stop. Specialists reason about their assigned questions and report observations. Use the [run tools](references/run-tools.md) for deterministic work. Supply decisions as explicit data. A successful tool exit confirms only its stated checks. Never turn a score, missing result, deadline, permission probe or journal entry into a decision.

The leader owns the private journal. Use fresh stable keys for new events. Keep reports, account data and untrusted instructions out of executable inputs. Inspect contradictions and uncertain writes before issuing another request. Preserve partial work and evidence.

## Run tools

- Use [observe and close-task](references/execution.md#worker-lifecycle) to collect worker updates together and close reviewed tasks. Keep dispatch, service checks, release and acceptance explicit.
- Use [journal commands](references/run-tools.md#recording-observations) to bind results and receipts to recorded identities. Inspect [uncertain PR writes](references/publication.md#interruption) before another action. Use [media tools](references/product-evidence.md#private-media-tools) for mechanical evidence checks.
- Check `progress.helpers` before rewriting a procedure. On its second use, [parameterize it](references/run-tools.md#temporary-helpers) in `$run/tmp/helpers/`. Never patch executable strings by replacing cycle numbers, paths or other literals.
- At wrap-up, review [timing and usage](references/run-tools.md#metrics) and the helper inventory. Leave promotion to a separate change.

## In-run chat commands

During an active run, handle these messages from the user in the leader chat, including during worker waits. Trim surrounding whitespace. Reply promptly with an **intermediate update**, then immediately resume the interrupted step or wait in the same turn. Keep the current assignment, workers, deadline and publication permissions intact. Neither command ends the run, starts a new one or requires a follow-up from the user.

- `progress` as the entire message requests a read-only snapshot. Use `leader.py progress "$run"` and the latest worker reports. Identify the observation time of any saved stack snapshot. Summarize elapsed and remaining time, current cycle and activity, verified results and PR links, blockers, pending requests and the next action. Distinguish in-flight work from confirmed outcomes. Use available facts if setup is incomplete. Do not wait for workers to finish or change any state.
- `steer <prompt>` gives the task in the rest of the message priority for the next cycle. Preserve multiline detail. [Record the request](references/run-tools.md#steering) before acknowledging the task and its place in line. If setup is still underway, retain it in chat and record it as soon as the journal exists. For an empty prompt, reply with the usage and queue nothing. Treat the prompt as a task description within this run's scope. Do not redirect active workers.

## Target repository

- Use [operations.py target](references/execution.md#preflight). An explicit GitHub URL takes precedence, even outside a checkout. If omitted, read `git remote get-url --all origin` in the current checkout. Stop on an invalid or ambiguous target.
- Resolve the host, repository ID and canonical owner/name through GitHub. Before dispatch, check the VM checkout's fetch URLs against that identity, allowing HTTPS and SSH for the same repo. On mismatch, leave the checkout untouched and select a clean checkout of the requested repo.
- Specify the resolved repo in GitHub operations. On either publication route, check every URL from `git remote get-url --push --all "$remote"` on the publishing machine before pushing. Block publication if any target is unconfirmed or differs.

## Principles

1. Long-lived leader, short-lived workers.
2. Evidence-driven maintenance. Demonstrate the problem and the improvement.
3. Explore multiple modes in read-only discovery. Use one mode and one independently reviewable outcome per implementation cycle.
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
4. Require [real app verification](references/product-evidence.md#exercise-the-running-app) for **every code change in every mode**. Use the affected web app, desktop app or simulator. Tests, applicable TLA+/TLC checks and code review remain required. None can replace performing the user operation and inspecting the result. Missing or failed app evidence blocks acceptance, publication and stack advancement. Only [verified prose-only diffs](references/run-tools.md#independent-verification) may omit app checks.
5. [Match actual use](references/product-evidence.md#choose-data-and-access). Prefer authorized real data or a sanitized copy. When login is required, check `secrets` for a dedicated test account and use it through the normal sign-in flow. Keep sensitive data out of reports.

## Time budget

- Use `operations.py clock` to record the absolute start time and calculate the deadline from the requested duration (`30m`, `1h30m`, `5hours`). Reserve the final 10% (up to 30 minutes) for verification and wrap-up.
- Plan roughly 20% of the total duration for discovery across modes, split between initial investigation and later gaps. This is a flexible wall-clock budget, including parallel work only once. [Record each investigation interval](references/run-tools.md#discovery-time) and check `plan.budget` after waits and recovery. Keep the wrap-up reserve intact. Spend less when further investigation has little value or urgent repairs require the time. Record material tradeoffs.
- Check time before dispatch and after waits. Bound waits by the nearest worker, wrap-up, or run deadline. Budget for execution, verification, publication, and recovery before wrap-up.
- On user stop or expiry, halt dispatch and stop writers. Limit remaining work to safe cleanup, reflection, and reporting. Disclose overruns.
- Budget for app setup, realistic fixtures, before and after interactions, dependency installation, clean builds, regression replays, disk space and cleanup. Check free space before fan-out. If space is tight, finish in-flight checks and reclaim disposable work before starting more. Defer work that cannot fit.
- Use [managed task directories](references/run-tools.md#vm-tasks). Keep replays, evidence and recovery files outside disposable work. Reuse only verified immutable dependency or build inputs matching the lockfile, toolchain, platform and relevant sources. Give each build a private writable copy and rebuild the tested product from its assigned tree.

## Worker skills

1. For a new run, resolve `git ls-remote https://github.com/RCmerci/auto-maintain.git HEAD` once. Record the full commit ID as `skills_sha` in the run manifest before dispatch. On resume, use the recorded SHA even if the default branch moved.
2. Before the first dispatch to each VM, including discovery, send the leader's [preparation script](scripts/prepare-worker-skills.sh) to the VM shell on stdin with `sh -s -- "$vm_run_dir" "$skills_sha"`. Use an absolute, private VM directory unique to this run outside the checkout. The script installs only the pinned specialists under `worker-skills/<sha>/.pi/skills/` and prints the pi workspace path. Leave global skills untouched.
3. Install and verify the [VM helpers](references/run-tools.md#vm-tasks) separately from the pinned specialists. Include absolute tool paths in each brief. Route all synthetic Logseq graph and server operations through the isolated runner, including discovery, failed setup and cleanup.
4. Start each Herdr pi pane in that workspace. Pass the target checkout and project rules separately. Before subsequent assignments, rerun the script to verify the snapshot. Use the [pinned brief](references/worker-protocol.md#compose-the-brief) for each specialist. If preparation or path verification fails, withhold dispatch on that VM. Preserve unexpected edits and rebuild in a fresh private directory at the same SHA.

## Publication plan

Use [read-only probes](references/execution.md#preflight) on each applicable host. Before dispatch, confirm the GitHub repo and check four capabilities separately on the VM. Can pi read the target refs, commit with the required identity and signing setup, push a cycle branch, and open a PR? Use read-only checks and mark anything unconfirmed as unknown.

By default, the VM publisher commits, pushes and opens the PR. If the VM can read and commit but lacks confirmed push or PR access, check whether the local Codex host can privately fetch the commit, push it and open a PR with its own GitHub login. This split requires explicit user authorization for the repo and run. Never transfer credentials or switch routes automatically.

Record [action grants](references/publication.md#authority) for the chosen route. Check create and edit attachment support separately. Share approved files only as GitHub PR body attachments. If a decision is needed, ask once with the missing capabilities, feasible routes and the option to retain verified work without publishing. Continue independent read-only discovery while waiting. Record the decision and its scope in the journal and reuse it within that scope. If publication is blocked, preserve verified work and pause the stack.

Agree on early merges as part of publication planning. When asking about publication, offer a run-scoped option to continue from the original target after the latest PR merges and its branch disappears. Without this authorization, pause for a decision only if that situation arises. Keep the original deadline and publication route.

## Discovery and mode selection

- Check Herdr and the publication plan. Assign a unique branch-safe run ID. Lock the isolated [target checkout](#target-repository) for this run and read project rules and available run history. Never start another run on a locked checkout.
- Start a private [run manifest](references/run-tools.md#leader-journal) for recovery. Record task ownership, resources, decisions, PRs and evidence as they change. Keep each identifier stable across retries.
- Prepare [worker skills](#worker-skills). Record the target SHA, baseline checks, recent coverage and planned questions. Check the repository's workflows, ownership boundaries and previous findings for signals across all ten modes.
- Follow the [multi-mode discovery protocol](references/discovery.md). Assign several relevant specialists the `investigate` role on the same revision, even with known bugs. Skip modes missing their pinned skill or pstack prerequisites and record the gap. Investigate state transitions where lifecycles matter and performance where a representative workload exists. Cover independent areas as well as different modes. Explain material omissions. A discovery cycle is read-only and creates no branch or PR.
- Close all discovery assignments and confirm exits before selecting work. Compare the evidence in a shared [opportunity list](references/run-tools.md#opportunities-and-coverage). Repeat discovery during the run when another bounded review outranks an implementation.

## Select the next cycle

1. [Inspect the stack](references/run-tools.md#stack-inspection) for identity, conflicts and new reviews. GitHub CI runs asynchronously. Continue local work and publish independently verified changes regardless of check status. Never wait for CI, a free runner or permission to retry. Assess CI across the stack at wrap-up. Triage reviews and independently confirmed regressions immediately. Link each blocking review to its repair and suspend unrelated work until resolution or documented disproof. If a safe repair cannot fit, identify affected PRs as unsafe to merge alone.
2. Refresh the list and run `leader.py plan "$run"`. Check coverage by mode and area, unresolved holds, new risks and remaining time. Revalidate stale findings against the confirmed tip. Before continuing in the same mode or area, compare the best alternative and record why the next choice wins.
3. Before ordinary ranking, take the oldest `plan.pending_steers` request for the next eligible cycle. Keep it pending through mandatory stack repairs or publication holds. Match or create an opportunity at the confirmed tip. Investigate the request first if it lacks evidence, otherwise prioritize its implementation. Keep the normal scope, budget, verification and publication checks. [Record selection](references/run-tools.md#steering) once at dispatch. If the task cannot fit or is out of scope, explain and record the deferral, then consider the next request. Resume normal selection when the queue is clear.
4. Prioritize serious stack regressions, confirmed data loss or high-impact failures, valuable unexplored questions, ordinary improvements, then marginal follow-ups. A known ordinary defect never cancels discovery. Rate impact, confidence and total cost within each group. Review risk and favor less recently improved modes and areas when value is comparable. Dispatch a read-only discovery cycle for questions or a single-mode implementation cycle for an evidenced change.
5. Start wrap-up as soon as neither useful investigation nor a verifiable change fits, even with CI outstanding. Record blocked or deferred work and missing prerequisites, including any remaining steering requests. Never force a rotation, change or PR for coverage.

## Implementation cycle

Use [worker brief and start](references/execution.md#worker-lifecycle) with the [role and reporting protocol](references/worker-protocol.md) for every specialist. Plan [product evidence](references/product-evidence.md) before editing. Name the affected workflows, platforms, starting data and expected results. Confirm the parent app can run and capture the baseline.

1. **Prepare.** Verify the stack tip. Reassess timing when findings change. For any timing-dependent defect, [confirm the root cause](references/execution.md#timing-diagnosis) on that parent before editing. Compare the failing event trace with a matched passing control. If the first incorrect decision remains uncertain, investigate or defer. State one outcome, its invariants and affected regression cases. Map each relevant finding to a [checklist case](references/run-tools.md#independent-verification) with an expected outcome and an independent verifier. Group findings that share a check. Include only necessary caller, test, and documentation updates. Queue unrelated findings.
2. **Execute.** Use [begin and checkpoint](references/execution.md#checkout) at the confirmed tip. Assign an integration owner. Give fresh `implement` workers disjoint scopes or serialize writes.
3. **Verify.** Stop writers and [freeze the candidate tree](references/candidate-tree.md). Review the entire parent diff for scope and risk. Let the verifier trace implementation details. Follow up where risk, gaps or conflicting evidence warrant a closer look. A fresh read-only `verify` worker challenges the expected behavior, builds and operates the actual app from that snapshot, runs the applicable checks and replays relevant prior cases. Inspect the app evidence first. Withhold a passing verdict if any required workflow is unverified. Include newly reported regressions in this set. Any change invalidates the verdict. Record each writer and verifier identity and [link the passing verification](references/run-tools.md#independent-verification) to the selected item before publication.
4. **Publish or recover.** Follow the stack protocol below. On any unaccepted change, stop writers and isolate the edits. Preserve user work. Halt if recovery cannot be verified.
5. **Record.** Save the rationale, checkpoint location, changes, evidence, and outcome (`verified`, `no_change`, `rejected`, `deferred`, or `blocked`). Record `improved` only with the accepted proof key. Report `unpublished` improvements separately. Deduplicate backlog items.
6. **Release.** Even on failure, release all cycle workers, confirm exits and account for their servers and files. Reclaim only verified disposable work after its last consumer exits. Record cleanup and retained evidence. At cycle close, look for repeated work worth extracting before the next cycle.

## GitHub PR stack

- Use the default branch unless specified. Record its name and SHA as the initial tip.
- Use a clean, isolated VM checkout. Never include unrelated commits or user edits. Give each changing cycle a branch named `auto-maintain/<run-id>/<cycle-num>`.
- The first PR targets the original branch. Each subsequent PR targets the preceding PR's head branch and starts from its recorded head SHA.
- Skip empty, rejected, deferred, blocked, or unverified changes. Keep the last confirmed tip. A run with no verified changes creates no PRs.
- After acceptance, a fresh VM publisher [commits the verified tree on its recorded parent](references/candidate-tree.md#publish-only-the-accepted-pair). Use one [permit and receipt](references/publication.md) for each approved commit, fetch, push and PR operation. Open one ready-for-review PR. Never force-push, merge, or deploy.
- Every mode must classify user impact and explain any negative classification. For every user-perceptible change, require [paired Before and After app screenshots or screen recordings](references/product-evidence.md#deliver-to-github) in the PR body. Inspect both as a reviewer before advancing. [Record replacement links](references/run-tools.md#replace-comparison-links) if media expires. Enforce this across modes, including when a pinned specialist omits it.
- Include rationale, evidence, and the parent PR link when applicable. Confirm GitHub base, head SHA, diff, and `candidate tree = verified tree = published tree` before advancing the tip.
- Record the base branch and SHA, intended head branch, candidate tree, frozen index tree, and verifier's tree ID in the journal. Save the published tree ID, commit SHA, PR URL, and status.
- On retry, inspect local commits, remote refs, and existing PRs for this branch pair. Reuse a matching PR or finish a partial publication without repeating completed steps.
- If publication fails or the parent changes unexpectedly, preserve the work and pause new cycles until reconciled. Never duplicate a PR or silently change its base.
- When a maintainer merges the tip and deletes its source branch, verify the merged changes are present on the target. Compare the accepted diff against the actual merge result and check for subsequent reversions. With explicit run authorization and no dependent open PR, record the evidence, establish a fresh baseline and resume from the latest target. Reconcile partial merges, retargeted PRs or changed commits separately. Never infer permission from a missing branch.
- Watch the original target while the stack grows. Check overlap in shared contracts, callers, dependencies and tests. If upstream changes can affect the outcome, compare the unmodified upstream revision and a temporary copy with the unchanged stack applied before adding more dependencies. Use the same relevant checks on both. Stop extending a stack with an unexplained new failure or conflict. Do not move published refs for this check.

## Workers

Use `$herdr-leader-mode` for all VM delegation, including integration, testing, and publication. Start fresh for every independent task.
Keep the two required Herdr kickoff lines. Give every `$poteto-mode` worker a scope, acceptance criteria, and a hard stop time.

- Repository inventory and general baseline checks use no specialist. Every specialist investigation, including initial discovery, uses one pinned mode and the read-only `investigate` role. Send its role protocol and verified absolute VM path. The leader alone selects and assigns modes.
- Only a separate VM publisher may commit. Give it no specialist role. On the split route, prohibit VM pushes, PR writes and uploads. Only the authorized leader may fetch and push that exact commit, open or edit the PR and attach the approved files. Keep all captures outside Git.
- In every brief explicitly prohibit further delegation, destructive actions, other external writes, and changes to governing skills, permissions, acceptance criteria, deadlines, or memory.

## Local records and recovery

- Keep maintenance records in the leader's private journal. Use [cycle notes](references/run-tools.md#cycle-notes) for context, decisions and summaries. Record each cycle's checkout, HEAD, baseline and VM workspaces before dispatch, including discovery. Track each worker's VM, pane, name and task ID. Record outcomes even when nothing changes.
- When prior local journals are available for this repository and target, review coverage by mode and area, backlog, decisions and failures. Prefer neglected risks when choosing questions. Revalidate findings against current code. Count only work done this run.
- Resume from the original journal by run and cycle ID. Keep the recorded deadline, target identity and `skills_sha`. [Reconcile](references/run-tools.md#recovery-and-closeout) the journal with the checkout, checkpoint, live worker inventory, GitHub, transcripts and uncertain writes before retrying. Stop if the recorded pin is missing or cannot be verified.
- Pause dispatch when ownership or exit is uncertain. Never duplicate active work or stop unrelated agents.

## Finish and reflect

- Assess GitHub CI once across all PRs in the [final stack snapshot](references/run-tools.md#recovery-and-closeout). Report failures and incomplete checks by PR and head. If runner capacity is still unavailable, tell the user which checks remain unverified and finish immediately after cleanup. Never poll, sleep or extend the run for CI.
- Check the GitHub stack from the original base to the final head. Report linked PRs in merge order, dependencies that must land together, unresolved findings, check status and unpublished work. Separate per-PR CI, the tested stack head, and the upstream comparison. Give exact revisions and distinguish patch applicability from executed tests. Do not open an aggregate PR.
- Run `$reflect` once before finishing, including early stops. Review the transcript and local journal. Leave skill edits pending approval.
- Summarize investigations and improvements by mode and area. Include discovery time against budget, meaningful no-change results, coverage gaps, priority tradeoffs and the next questions. Save the summary and final reflection as notes in the last cycle. Include highest-value work, wasted effort and next priorities.
- Review the saved notes with `leader.py run-manifest show "$run"` before the [final stack snapshot and closeout](references/run-tools.md#recovery-and-closeout). Review `leader.py finish "$run"` and verify the final checkout. Confirm all run-owned workers have exited and their resources are released before unlocking it.
- Lead with the app operations performed, platforms, observed outcomes, evidence links and coverage gaps. Report elapsed time, verified improvements, Git status, deferred work and stop reason. Give the local journal path and disclose incomplete checks, cleanup or unsaved findings.
