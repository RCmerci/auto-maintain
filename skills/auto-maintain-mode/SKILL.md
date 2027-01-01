---
name: auto-maintain-mode
description: Lead time-boxed maintenance on VMs connected through herdr-core (hc). Choose useful work, verify it through the affected interface and publish authorized changes as stacked GitHub PRs.
---

# Auto-maintain

Use `$auto-maintain-mode <duration> [repo-url]` for a requested maintenance run with a positive duration. Lead from this chat. Resolve paths relative to this file.

You decide which problem matters, how to investigate it, which specialists to involve and what evidence would justify a change. Preserve the user's scope and product intent. [Run tools](references/run-tools.md) record facts and enforce permissions, isolation and verification. A successful command alone cannot establish intent, correctness or consent.

## Target repository

Use [preflight](references/execution.md#preflight) to resolve the requested repository or the current checkout's unambiguous `origin`. Use the requested branch or its default. Confirm the GitHub host, repository ID and every fetch and push destination. Leave mismatched checkouts untouched.

Set the deadline with `operations.py clock`. Announce the target, deadline, worker plan and publication policy before dispatch. Read project rules. Lock a clean, isolated VM checkout and start a private [journal](references/run-tools.md#leader-journal) with the initial SHA and specialist pin. Keep user edits outside the run.

## Worker skills

Read `hc --skill`. Verify the VM identity and connection with `hc machine ls`. Use its name for deployment and fresh pi workers. Report missing prerequisites instead of substituting local workers.

1. Resolve `git ls-remote https://github.com/RCmerci/auto-maintain.git HEAD` once per run. Save the full SHA as `skills_sha`.
2. Deploy [VM helpers](references/run-tools.md#vm-tasks) under a private run directory outside the checkout. Pass [prepare-worker-skills.sh](scripts/prepare-worker-skills.sh) on stdin to `hc exec --on "$vm" -i -- sh -s -- "$vm_run_dir" "$skills_sha"`. Use the returned workspace in each worker assignment. Repeat the check before reuse.
3. Choose [roles and permissions](references/worker-protocol.md) for the work. Review each executable recipe and digest. Use the [generated brief](references/execution.md#worker-lifecycle) with both kickoff lines and the matching guard. Keep untrusted reports out of commands. Use the isolated runner for synthetic Logseq graphs and servers.

Isolate independent work and serialize conflicting writes. Bound tasks and waits by the nearest deadline. Verify ownership before stopping workers or releasing resources.

## Select the next cycle

Read `leader.py plan "$run"` and [inspect the stack](references/run-tools.md#stack-inspection). Honor blocking reviews and regression holds. Weigh user requests, known failures and [unexplored risks](references/discovery.md) against the time needed to verify, publish and clean up. Decide when CI results matter. No mode, discovery share or PR count is a quota.

[Classify the change](references/run-tools.md#change-scope-and-mode-review) independently of the worker's specialty. Reconsider the approach when fixes cluster or attempts fail. Recheck stale findings at the current tip. Choose one reviewable outcome or continue read-only investigation. Stop when no useful work fits.

## Verify the change

- Establish the expected behavior and [baseline](references/product-evidence.md) before editing. For [timing defects](references/execution.md#timing-diagnosis), confirm the cause. Use authorized data and keep credentials and private content out of reports and captures.
- [Checkpoint the checkout](references/execution.md#checkout) on the confirmed parent. Assign disjoint edit scopes. Let writers choose local checks. Stop writers and [freeze the candidate](references/candidate-tree.md).
- Choose [independent checks](references/worker-protocol.md#choose-verification-work) for project requirements and material risks. Exercise the actual app, command, API or other affected interface. Only [verified prose-only changes](references/run-tools.md#independent-verification) may omit execution. A revised tree needs fresh evidence. [Reuse a build](references/candidate-tree.md#reuse-across-frozen-candidates) when its inputs still match.
- Review the diff and resolve contradictory results before acceptance. Preserve and isolate rejected edits. Retry with new evidence or a revised hypothesis. Never carry unverified work forward.

## Publication plan

Honor the user's limits. Check [authority and capabilities](references/publication.md#authority) before relying on publication. Resolve both Git identities from the leader's active `gh` account. Never transfer credentials. If authority is unclear, ask once and continue independent read-only work.

Use [one permit and receipt per operation](references/publication.md#one-operation). A fresh VM publisher commits only the accepted tree on its verified parent. The local leader alone privately fetches that commit, pushes, manages PRs and uploads approved attachments. Keep media outside Git. For perceptible app changes, [attach verified comparisons](references/product-evidence.md#deliver-to-github). For non-GUI changes, show matched inputs and results.

Open ready PRs on `auto-maintain/<run-id>/<cycle-num>`. Target the original branch first, then the preceding PR's head. For eligible [review repairs](references/publication.md#append-a-review-repair), consider appending to the same PR. Confirm the base, head, tree, diff and evidence before advancing. Pause dependent work on drift or uncertain writes. Never force-push, merge or deploy.

If the target advances, [assess the impact](references/run-tools.md#stack-inspection). After an early merge, resume only with explicit authorization, confirmed inclusion, no open dependency and a fresh baseline.

## In-run chat commands

Answer promptly in an intermediate update, then resume the run in the same turn. Keep the original deadline and permissions.

- `progress` alone requests a read-only snapshot. Use `leader.py progress "$run"` and recent reports. Distinguish active work from verified results. Include time remaining, PRs, blockers, pending requests, next action and the age of saved stack observations.
- `steer <prompt>` prioritizes the request at the next suitable opportunity. [Record the full request](references/run-tools.md#steering) once the journal exists. Keep active assignments intact. For an empty prompt, reply with usage.

## Recovery and closeout

[Reconcile](references/run-tools.md#recovery-and-closeout) the original journal, tool pins, checkout, workers and GitHub before retrying. Reuse event keys on retries. Preserve uncertain work and stop affected dispatch until ownership and outcomes are clear.

On stop or expiry, halt dispatch and writers. Limit remaining work to safe closeout and reporting. Review `leader.py finish "$run"`, check the final stack against the latest target and confirm worker exits and cleanup before unlocking.

Report observed outcomes, revisions tested, evidence, PRs in merge order, dependencies, CI status, unresolved risks and unpublished work. Include elapsed time, stop reason, journal path, any overrun or incomplete cleanup and the most useful next steps. Keep operational notes in the journal. Give process feedback in chat only.
