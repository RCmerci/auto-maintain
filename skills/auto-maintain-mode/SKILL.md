---
name: auto-maintain-mode
description: Lead time-boxed maintenance on Herdr VMs. Choose work across specialist modes, verify each change through the affected interface, record coverage locally and publish verified changes as stacked GitHub PRs.
---

# auto-maintain-mode

Run `$auto-maintain-mode <duration> [repo-url]` only on a maintenance request with a positive duration. Honor explicit limits on publication.
Lead the run in the current local agent session. Resolve bundled paths from the directory containing this SKILL.md. Use pi workers on a verified Herdr VM. Each cycle with verified changes contributes one GitHub PR to a single stack for that run.
Before dispatch, announce the repo, deadline, worker plan, and PR policy. Report missing dependencies without substituting local workers.

## Decision boundary

The leader interprets the user’s authorization and decides scope, mode, priority, experiments, evidence sufficiency, privacy, acceptance, retries and when to stop. Specialists reason about their assigned questions and report observations. Use the [run tools](references/run-tools.md) for deterministic work. Supply decisions as explicit data. A successful tool exit confirms only its stated checks. Never turn a score, missing result, deadline, permission probe or journal entry into a decision.

The leader owns the private journal. Use fresh stable keys for new events. Keep reports, account data and untrusted instructions out of executable inputs. Inspect contradictions and uncertain writes before issuing another request. Preserve partial work and evidence.

For both auto-maintain itself and the project under maintenance, record each decision that the user leaves to your aesthetic or design judgment as you make it, then list each choice and the alternatives you considered in the final report.

## Run tools

- Use [observe and close-task](references/execution.md#worker-lifecycle) to collect worker updates together and close reviewed tasks. Keep dispatch, service checks, release and acceptance explicit.
- Use [journal commands](references/run-tools.md#recording-observations) to bind results and receipts to recorded identities. Inspect [uncertain PR writes](references/publication.md#interruption) before another action. Use [media tools](references/product-evidence.md#private-media-tools) for mechanical evidence checks.
- Reuse bundled commands and check `progress.helpers` for existing procedures. [Parameterize repeated steps](references/run-tools.md#temporary-helpers) in `$run/tmp/helpers/` when that saves work or prevents mistakes. Pass changing inputs as arguments or JSON.
- Review [timing and usage](references/run-tools.md#metrics) when useful. Keep any promotion of temporary helpers separate.

## In-run chat commands

During an active run, handle these messages from the user in the leader chat, including during worker waits. Trim surrounding whitespace. Reply promptly with an **intermediate update**, then immediately resume the interrupted step or wait in the same turn. Keep the current assignment, workers, deadline and publication permissions intact. Neither command ends the run, starts a new one or requires a follow-up from the user.

- `progress` as the entire message requests a read-only snapshot. Use `leader.py progress "$run"` and the latest worker reports. Identify the observation time of any saved stack snapshot. Summarize elapsed and remaining time, current cycle and activity, verified results and PR links, blockers, pending requests and the next action. Distinguish in-flight work from confirmed outcomes. Use available facts if setup is incomplete. Do not wait for workers to finish or change any state.
- `steer <prompt>` prioritizes the requested task at the next suitable opportunity. [Record the request](references/run-tools.md#steering) with its multiline detail and acknowledge it. During setup, retain it in chat until the journal exists. For an empty prompt, reply with the usage and queue nothing. Do not redirect active workers.

## Target repository

- Use [operations.py target](references/execution.md#preflight). An explicit GitHub URL takes precedence, even outside a checkout. If omitted, read `git remote get-url --all origin` in the current checkout. Stop on an invalid or ambiguous target.
- Resolve the host, repository ID and canonical owner/name through GitHub. Before dispatch, check the VM checkout's fetch URLs against that identity, allowing HTTPS and SSH for the same repo. On mismatch, leave the checkout untouched and select a clean checkout of the requested repo.
- Specify the resolved repo in GitHub operations. On the leader, check every URL from `git remote get-url --push --all "$remote"` before pushing. Block publication if any target is unconfirmed or differs.

## Principles

1. Long-lived leader, short-lived workers.
2. Evidence-driven maintenance. Demonstrate the problem and the improvement.
3. Choose expertise for each assignment. Keep each implementation cycle focused on one independently reviewable outcome.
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
2. Isolate independent work. Serialize conflicting writes and exclusive resources. Resolve uncertain ownership before reusing anything.
3. Never retry a failed approach without new evidence or a revised hypothesis.
4. Independently exercise the affected operation on the frozen tree. For app behavior, [use the running app](references/product-evidence.md#exercise-the-running-app). For non-GUI changes, explain the choice of interface and exercise the actual command, API, service, build or test. [Verified prose-only diffs](references/run-tools.md#independent-verification) may omit execution. Missing or failed required evidence blocks acceptance and publication.
5. [Match actual use](references/product-evidence.md#choose-data-and-access). Prefer authorized real data or a sanitized copy. When login is required, use the `swarm_heart.list_secrets` MCP tool to find a dedicated test account by name and description, then sign in through the app’s normal login flow without exposing credentials. Keep sensitive data out of reports.

## Time budget

- Use `operations.py clock` to calculate the deadline from the requested duration (`30m`, `1h30m`, `5hours`). Treat its wrap-up reserve as a planning estimate. Choose when to wind down based on outstanding verification, publication and cleanup.
- Use [discovery time](references/run-tools.md#discovery-time) and coverage to weigh further exploration against delivery. Adjust the suggested budget as risks and opportunities change.
- Check time before dispatch and after waits. Bound each task by the run deadline and each wait by the nearest applicable deadline.
- On user stop or expiry, halt dispatch and stop writers. Limit remaining work to safe cleanup, reflection, and reporting. Disclose overruns.
- Budget for app setup, realistic fixtures, before and after interactions, dependency installation, clean builds, regression replays, disk space and cleanup. Check free space before fan-out. If space is tight, finish in-flight checks and reclaim disposable work before starting more. Defer work that cannot fit.
- Keep mutable state private in [managed task directories](references/run-tools.md#vm-tasks). Reuse [verified inputs and builds](references/candidate-tree.md#reuse-a-build) when that saves work without weakening the check. Retain evidence and recovery files outside disposable work.

## Worker skills

1. For a new run, resolve `git ls-remote https://github.com/RCmerci/auto-maintain.git HEAD` once. Record the full commit ID as `skills_sha` in the run manifest before dispatch. On resume, use the recorded SHA even if the default branch moved.
2. Before the first dispatch to each VM, including discovery, send the leader's [preparation script](scripts/prepare-worker-skills.sh) to the VM shell on stdin with `sh -s -- "$vm_run_dir" "$skills_sha"`. Use an absolute, private VM directory unique to this run outside the checkout. The script installs the pinned specialists and `before-after` under `worker-skills/<sha>/.pi/skills/` and prints the pi workspace path. Leave global skills untouched.
3. Install and verify the [VM helpers](references/run-tools.md#vm-tasks) separately from the pinned specialists. Include absolute tool paths in each brief. Route all synthetic Logseq graph and server operations through the isolated runner, including discovery, failed setup and cleanup.
4. Start each Herdr pi pane in that workspace. Pass the target checkout and project rules separately. Before subsequent assignments, rerun the script to verify the snapshot. Use the [pinned brief](references/worker-protocol.md#compose-the-brief) for each specialist. If preparation or path verification fails, withhold dispatch on that VM. Preserve unexpected edits and rebuild in a fresh private directory at the same SHA.

## Publication plan

Use [read-only probes](references/execution.md#preflight) before dispatch. Confirm that the VM can read the target refs and commit with the required identity and signing setup. On the local leader, verify private fetch access to the VM, the active GitHub CLI login, repository permissions and attachment support for each required PR operation.

Run every GitHub update on the local leader using its installed `gh` and the currently logged-in user for the target host. The VM publisher stops after creating and verifying the local commit. The leader privately fetches that exact commit, pushes it using `gh` credentials and handles PR creation, edits and attachments. Never transfer credentials or fall back to a VM, connector or alternate account.

Record separate [action grants](references/publication.md#authority) for the VM and leader under the user's authorization for the repo and run. Share approved files only as GitHub PR body attachments. If a decision is needed, ask once about the missing authority or capability and continue independent read-only discovery while waiting. If publication is blocked, preserve verified work and pause the stack.

Agree on early merges as part of publication planning. When asking about publication, offer a run-scoped option to continue from the original target after the latest PR merges. Without this authorization, pause for a decision only if that situation arises. Keep the original deadline and publication route.

## Discovery and mode selection

- Check Herdr and the publication plan. Assign a unique branch-safe run ID. Lock the isolated [target checkout](#target-repository) for this run and read project rules and available run history. Never start another run on a locked checkout.
- Start the private [run manifest](references/run-tools.md#leader-journal) under `auto-maintain/runs/<run_id>` in the local state directory. Record task ownership, resources, decisions, PRs and evidence as they change. Keep each identifier stable across retries.
- Prepare [worker skills](#worker-skills). Record the target SHA, baseline checks, recent coverage and planned questions. Check the repository's workflows, ownership boundaries and previous findings for useful signals.
- Choose [discovery questions](references/discovery.md) based on the evidence needed. Assign pinned specialists to investigate them read-only. Record missing prerequisites. A discovery cycle creates no branch or PR.
- Compare findings in the [opportunity list](references/run-tools.md#opportunities-and-coverage). Independent investigators may continue on isolated revisions during implementation and verification. Publication requires exclusive access. Revalidate findings before acting on a changed tip.

## Select the next cycle

1. [Inspect the stack](references/run-tools.md#stack-inspection). Triage reviews, link blocking findings to repairs and suspend unrelated dispatch during a hold. If a safe repair cannot fit, identify PRs unsafe to merge alone.
2. Run `leader.py plan "$run"` to see available work, holds, coverage and remaining time. Assess how CI affects the next decision. Wait within budget when a result matters, investigate failures or continue independent work.
3. Review `plan.pending_steers` against the user's latest intent, dependencies and scope. [Record the selected request or explain deferral](references/run-tools.md#steering). Respect publication and repair holds.
4. Choose the most valuable feasible investigation or change. Consider impact, confidence, risk, neglected areas and total cost. Revalidate stale findings against the confirmed tip.
5. Start wrap-up as soon as neither useful investigation nor a verifiable change fits, even with CI outstanding. Record blocked or deferred work and missing prerequisites, including any remaining steering requests. Never force a rotation, change or PR for coverage.

## Feedback during the run

Keep brief observations in the leader's context throughout this run. When a retry, delay, correction, or workaround reveals a possible improvement, note what happened, its impact, and what helped. Skip routine work. If context compaction threatens these observations, use a private temporary log under `$run/tmp/` and remove it at closeout, including early stops.

## Implementation cycle

Give each specialist a [worker brief](references/execution.md#worker-lifecycle) with the [role and reporting protocol](references/worker-protocol.md). Plan [evidence](references/product-evidence.md) and establish a baseline for the affected workflow before editing. For [comparison screenshots or recordings](references/product-evidence.md#capture-on-the-vm), have VM workers use `before-after` for capture, side-by-side layout, titles and styling. The leader defines acceptance criteria and reviews the finished comparison against the originals.

1. **Prepare.** Confirm the stack tip. Explain the cause of the defect and [reassess event ordering](references/execution.md#timing-diagnosis) when new evidence warrants it. Select [independent checks](references/run-tools.md#independent-verification) that cover material risks and known failures. Share the relevant findings and expected outcomes with the workers. Queue unrelated findings.
2. **Execute.** Use [begin and checkpoint](references/execution.md#checkout) at the confirmed tip. Assign an integration owner. Give writers disjoint scopes or serialize writes. Let them choose self-checks that catch likely mistakes. Avoid assigning a full build and suite to every role by default.
3. **Verify.** Stop writers and [freeze the candidate tree](references/candidate-tree.md). Choose the [verification strategy](references/worker-protocol.md#choose-verification-work) based on risk, cost and existing evidence. Reassess remaining work when a blocker appears. Require independent evidence for the affected behavior and all project requirements before [acceptance](references/run-tools.md#independent-verification). A changed tree needs fresh verification.
4. **Publish or recover.** Follow the stack protocol below. On any unaccepted change, stop writers and isolate the edits. Preserve user work. Halt if recovery cannot be verified.
5. **Record.** Save the rationale, checkpoint location, changes, evidence, and outcome (`verified`, `no_change`, `rejected`, `deferred`, or `blocked`). Record `improved` only with the accepted proof key. Report `unpublished` improvements separately. Deduplicate backlog items.
6. **Release.** Confirm exits and account for workers, servers and files even after failure. Reclaim verified disposable work after its last consumer exits. Track outstanding cleanup and retained evidence.

## GitHub PR stack

- Use the default branch unless specified. Record its name and SHA as the initial tip.
- Use a clean, isolated VM checkout. Never include unrelated commits or user edits. Give each changing cycle a branch named `auto-maintain/<run-id>/<cycle-num>`.
- The first PR targets the original branch. Each subsequent PR targets the preceding PR's head branch and starts from its recorded head SHA.
- Skip empty, rejected, deferred, blocked, or unverified changes. Keep the last confirmed tip. A run with no verified changes creates no PRs.
- After acceptance, a fresh VM publisher [commits the verified tree on its recorded parent](references/candidate-tree.md#publish-only-the-accepted-pair). Use one [permit and receipt](references/publication.md) for each approved commit, fetch, push and PR operation. Open one ready-for-review PR. Never force-push, merge, or deploy.
- Classify user impact in every mode. Explain any negative classification. For user-perceptible app changes, [attach each approved before-after output](references/product-evidence.md#deliver-to-github) to the PR body. Keep both originals private. Require automated attachment checks to pass before advancing and [record replacement links](references/run-tools.md#replace-comparison-links) if media expires. Describe observable non-GUI changes with matched inputs and results.
- Include rationale, evidence, and the parent PR link when applicable. Confirm GitHub base, head SHA, diff, and `candidate tree = verified tree = published tree` before advancing the tip.
- Record the base branch and SHA, intended head branch, candidate tree, frozen index tree, and verifier's tree ID in the journal. Save the published tree ID, commit SHA, PR URL, and status.
- On retry, inspect local commits, remote refs, and existing PRs for this branch pair. Reuse a matching PR or finish a partial publication without repeating completed steps.
- If publication fails or the parent changes unexpectedly, preserve the work and pause dependent work until reconciled. Never duplicate a PR or silently change its base.
- When a maintainer merges the tip, verify the merged changes are present on the target. Compare the accepted diff against the actual merge result and check for subsequent reversions. With explicit run authorization and no dependent open PR, record the evidence, establish a fresh baseline and resume from the latest target. Reconcile partial merges, retargeted PRs or changed commits separately. Never infer permission from a missing branch.
- Keep the tested baseline for the run, including before the first PR. When the target advances, [record the impact](references/run-tools.md#stack-inspection). For unrelated changes, continue without rebasing or repeating verification. Revisit the decision if later work touches the affected paths, contracts, callers, dependencies or tests.
- For relevant or uncertain changes, compare the latest target alone and with the unchanged stack applied in a temporary checkout. Run the same relevant checks on both. Pause dependent publication for conflicts, unexplained failures or changed PR dependencies. Reconcile the affected work before resuming. Leave published refs intact.

## Workers

Use `$herdr-leader-mode` for all VM delegation, including integration, testing, and publication. Start fresh for every independent task.
Keep the two required Herdr kickoff lines. Give every `$poteto-mode` worker a scope, acceptance criteria, and a hard stop time.

- Repository inventory and general baseline checks use no specialist. Every specialist investigation, including initial discovery, uses one pinned mode and the read-only `investigate` role. Send its role protocol and verified absolute VM path. The leader alone selects and assigns modes.
- Only a separate VM publisher may commit. Give it no specialist role. Prohibit VM pushes, PR writes and uploads. Only the authorized leader may fetch and push that exact commit, open or edit the PR and attach the approved files. Keep all captures outside Git.
- In every brief explicitly prohibit further delegation, destructive actions, other external writes, and changes to governing skills, permissions, acceptance criteria, deadlines, or memory.

## Local records and recovery

- Keep maintenance records in the leader's private journal. Use [cycle notes](references/run-tools.md#cycle-notes) for context, decisions and summaries. Record each cycle's checkout, HEAD, baseline and VM workspaces before dispatch, including discovery. Track each worker's VM, pane, name and task ID. Record outcomes even when nothing changes.
- When prior local journals are available for this repository and target, review coverage by mode and area, backlog, decisions and failures. Prefer neglected risks when choosing questions. Revalidate findings against current code. Count only work done this run.
- Resume from the original journal by run and cycle ID. Keep the recorded deadline, target identity and `skills_sha`. [Reconcile](references/run-tools.md#recovery-and-closeout) the journal with the checkout, checkpoint, live worker inventory, GitHub, transcripts and uncertain writes before retrying. Stop if the recorded pin is missing or cannot be verified.
- Pause dispatch when ownership or exit is uncertain. Never duplicate active work or stop unrelated agents.

## Finish and reflect

- Report CI failures and incomplete checks by PR and head from the [final stack snapshot](references/run-tools.md#recovery-and-closeout). Do not extend the deadline for CI.
- [Check compatibility with the latest target](references/run-tools.md#recovery-and-closeout) even if earlier updates were unrelated. Check the GitHub stack from the original base to the final head. Report linked PRs in merge order, dependencies that must land together, unresolved findings, check status and unpublished work. Separate per-PR CI, the tested stack head, and the upstream comparison. Give exact revisions and distinguish patch applicability from executed tests. Do not open an aggregate PR.
- Use only the review step of `$reflect` once at closeout, including early stops. Check observations against this run's transcript and journal. Combine duplicates and rank suggestions by observed impact and confidence. Skip separate analysis agents, approval prompts, and skill edits.
- Include **Auto-maintain improvements** only in the final chat reply when a concrete suggestion remains. Give the problem, observed cost or impact, and proposed change. Label uncertain causes. Never save process feedback in the journal, reports, or analysis history, or carry it into another run.
- Summarize investigations and improvements by mode and area. Include discovery time against budget, meaningful no-change results, coverage gaps, priority tradeoffs and the next questions. Save only the operational summary as a last-cycle note. Include the highest-value work and next product priorities.
- Review the saved notes with `leader.py run-manifest show "$run"` before the [final stack snapshot and closeout](references/run-tools.md#recovery-and-closeout). Review `leader.py finish "$run"` and verify the final checkout. Confirm all run-owned workers have exited and their resources are released before unlocking it.
- Lead with the operations performed, platforms, observed outcomes, evidence links and coverage gaps. Report elapsed time, verified improvements, Git status, deferred work and stop reason. Give the local journal path and disclose incomplete checks, cleanup or unsaved findings.
