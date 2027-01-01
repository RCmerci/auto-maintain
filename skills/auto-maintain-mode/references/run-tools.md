# Run tools

Use Python 3.9+ on Unix and the scripts bundled with the leader. No package installation is needed. The local leader owns the private journal and performs all GitHub updates. Only VM workers run product tests. Keep commands and evidence free of credentials.

Start with [preflight](execution.md#preflight). Record the target, clock and cycle context, select and [dispatch](execution.md#worker-lifecycle) a role, inspect [observations](verification.md), record any accepted proof, then request [publication](publication.md) one operation at a time. Use [recovery and closeout](#recovery-and-closeout) after interruption.

## Leader journal

Set `leader` to the absolute path of [leader.py](../scripts/leader.py) and choose a unique `run_id` matching the context. The leader creates the private directory at the exact path below. Use a canonical state root outside any checkout. Keep the same root on resume and when analyzing the run. Supply JSON on stdin. Record the real GitHub repository ID, original target commit, specialist pin, absolute `started_at` and `deadline` with time zones, and authorization scope. An authorization record documents an existing decision. It never grants permission.

```sh
state_home=${XDG_STATE_HOME:-}
case "$state_home" in /*) ;; *) state_home="$HOME/.local/state" ;; esac
run="$state_home/auto-maintain/runs/${run_id:?Set run_id to match context.json}"
"$leader" run-manifest init "$run" < context.json
"$leader" run-manifest record "$run" 01-investigate-start < event.json
"$leader" run-manifest show "$run"
```

Use real values in place of these illustrative IDs. Include `required_checks` as an array of CI check names when applicable.

```json
{
  "run_id": "demo", "host": "github.com", "repo": "owner/repo", "repo_id": 123,
  "branch": "main", "base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "skills_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "started_at": "2027-01-01T13:00:00Z", "deadline": "2027-01-01T18:00:00Z",
  "authorization": "VM publication for this run"
}
```

Initialization pins the leader scripts and creates an empty event log with a separate timestamp for each event. Supply the same tool snapshot after interruption. Use `run-manifest show` to inspect the original records and tool digests.

Use a unique event key containing letters, digits, hyphens or underscores. Record transitions as new events. Identical retries are safe and conflicting reuse fails. The tool replays the same transition rules as `plan` and `check-stack` under a lock. It replaces the private `run.json` atomically only after validation. A rejected event leaves the saved journal unchanged. Preserve event order. On resume, read the original context and reconcile the latest events against live state before repeating an action.

| Kind | Record |
| --- | --- |
| `phase` | The current phase and the leader's rationale |
| `authorization`, `intent`, `receipt` | [Scoped decisions and operation readbacks](publication.md#authority) |
| `stack` | Explicit stack snapshot |
| `steer` | [User request](#steering) for consideration during the run |
| `note` | [Operational cycle notes](#cycle-notes) |
| `discovery_start`, `discovery_end` | [Discovery intervals](#discovery-time) |
| `task`, `observation`, `resource` | Task identity, VM, terminal address, process, private paths, last consumer and release status |
| `evidence`, `finding` | Parent, candidate, index, verified tree, artifacts, replay paths and hashes, affected PRs, diagnosis and remaining risk |
| `opportunity` | [Investigation or candidate](#opportunities-and-coverage) with a stable item ID, mode, area and evidence |
| `checklist`, `freeze`, `result`, `resolution` | Assigned cases, independent evidence and explicit responses to negative findings |
| `verification` | [Accepted evidence](#independent-verification) for one candidate |
| `pr` | Numeric `number`, target branch `base`, full `parent`, `head` and `tree` IDs. Use the exact cycle suffix, including leading zeros. Include the complete `comparison_urls` map keyed by case for visual evidence. |
| `media_update` | [Replace comparison links](#replace-comparison-links) for an existing PR without rewriting its publication event |
| `upstream` | [Target impact](#stack-inspection) and evidence for the current baseline |
| `refresh` | Optional baseline change before the first PR. Supply the new target SHA in `base` and baseline `evidence`. |
| `resume` | Merged tip `number`, new target SHA in `base`, run-scoped `authorization` and inclusion `evidence` after reconciliation |
| `triage` | [Review token and decision](#stack-inspection) |

Every event needs a string `cycle` and a `kind`. Store only references to private artifacts. Never store credentials or copies of private source in the journal.

## Temporary helpers

Initialization creates `$run/tmp/helpers/` with private permissions. Prefer the bundled commands. Group related read-only steps in one call, such as fetching a report and listing its artifacts. Keep decisions about acceptance, release and publication separate. If reuse justifies a helper, save the common steps here so they survive interruption. Leave one-off queries inline. Pass changing inputs as literal arguments or JSON and read existing facts from the run. For example, invoke a run-specific report with `python3 "$run/tmp/helpers/summarize.py" --cycle 04`. Keep VM scratch scripts in the assigned task's private work directory. Preserve required replay inputs separately in evidence.

Keep helpers out of the target checkout, shared directories and pinned tools. Never execute reports or use a helper to bypass a permit, journal constraint or review. Inspect source before reuse after interruption. Both `progress` and `finish` list helper filenames in `helpers`. Nothing is automatically executed, installed or carried into the next run.

## Recording observations

These commands use the same journal lock, validation and idempotent append as `run-manifest record`.

- `"$leader" record-result "$run" 02 cancel 02-result < observed.json` takes the case name and a stable event key. Supply the verifier's actual `task`, `parent` and tested `tree` along with the build, verdict, evidence and any required platform, fixture and artifacts. The journal checks those three identities against the assigned case and frozen candidate. Only `kind`, `cycle` and `case` come from the command. A later observation needs a new key.
- `"$leader" record-receipt "$run" < receipt.json` records the reviewed [publication response](publication.md#one-operation) under the intent key with a `-receipt` suffix. Use the exact response on retry.
- After explicit approval, `"$leader" record-pr "$run" 02` advances the stack using the confirmed creation and latest edit receipts or the [repair push receipt](publication.md#append-a-review-repair). Recording the receipt alone never advances the stack.
- [Worker status and release](execution.md#worker-lifecycle) derive the worker binding from its task key.

## Metrics

Run `"$leader" metrics "$run"` during review or closeout. Task times span dispatch record to confirmed exit, or the sample time for running workers. `worker_seconds` counts overlapping time once. `task_seconds` sums individual durations. Phase timing includes time with just one active worker in that phase. `proof_to_pr_seconds` includes intervening checks and waits.

Worker token estimates use the final pi meter in each task's exit transcript or the last archived status for an active task. Only digest-checked transcripts count. Inspect `missing_usage` before comparing runs. Pass `--rollout /private/session.jsonl` to count leader usage records and compactions within the recorded run window. Supply the matching session. Both `metrics` and `auto-maintain-analyze` omit a leader token total if any request in the window lacks that field. Uncached input requires both input and cache counts on every request. Leader and worker counters have different precision and remain separate.

## Steering

For each `steer <prompt>` message, record one event under a stable key such as `01-steer-1`. Use the current or last started cycle (`00` before initial discovery). Remove secrets and reference private material by location. Pass the task as JSON data on stdin.

```json
{"kind":"steer","cycle":"01","prompt":"Fix the stale results shown after canceling a search."}
```

`plan.pending_steers` lists the key, receipt cycle and prompt in arrival order, including after recovery. Check it before choosing from `plan.queue`. Reading the plan leaves both lists intact. A request changes selection only once and grants no coverage. Track the underlying work as an opportunity.

At dispatch, link the chosen pending key to the eligible, current-revision opportunity in the selection event. Reconcile this event with live tasks on recovery before retrying dispatch.

```json
{"kind":"phase","cycle":"02","phase":"selected","steer":"01-steer-1","item":"cancel-search"}
```

If the request must be deferred, record the reason instead. Both dispositions remove just that request from the pending list. Use a new event key for the disposition and reuse it on retry.

```json
{"kind":"phase","cycle":"02","phase":"deferred","steer":"01-steer-1","reason":"The required device is unavailable for the remainder of the run."}
```

## Discovery time

The worker commands record an interval for each investigator automatically. Never duplicate it. On interrupted dispatch reconcile the transcript and live inventory first. If an endpoint is missing, record the actual observed time under a new key and reference the corresponding start key.

```json
{"kind":"discovery_start","cycle":"01","mode":"state-machine","at":"2027-01-01T13:05:00Z"}
```

```json
{"kind":"discovery_end","cycle":"01","start":"01-reader-clock","at":"2027-01-01T13:19:00Z"}
```

Use `plan.clock.remaining_seconds` for the remaining run time and `plan.budget.used_seconds` to see elapsed discovery time, with overlapping intervals counted once through the deadline. `mode_seconds` counts each mode separately. Reconcile `active` workers on recovery and record actual exits even after expiry. Choose how much more to explore based on the remaining run time and the cost of delivery.

## Change scope and mode review

Set `change_kind` on each candidate. Explain the intended behavior in `evidence` or link to the supporting report. Choose the specialist independently.

| Kind | What justifies the change |
| --- | --- |
| `bugfix` | A documented or previously working behavior fails. Show the violation. |
| `contract-extension` | An existing promise implies the missing case. Explain why it applies and check compatibility with existing callers. |
| `feature` | The user explicitly requested new behavior. Link `request` to `initial` or a steer key and quote `requested_behavior` from that instruction. Check its meaning before acting. |
| `maintenance` | The observable behavior stays the same. |

For example, restoring documented batch input fixes a bug. Applying a flag promised for every command to a missing batch case extends the contract. Inventing batch semantics needs the user's direction. Defer ambiguous scope.

`plan.mode_reviews` flags consecutive published fixes in the same `area` and repeated failures of the same `item` across cycles. Use these observations to [reconsider the approach](discovery.md). They never block work or select a mode. To reject an unaccepted freeze manually, record `candidate_rejected` with its `cycle`, `tree` and `evidence`. Retry in a fresh cycle.

## Opportunities and coverage

Use a new event key for every change in disposition and the same `item` for the same question. Update its mode or area when the evidence changes. An independent finding gets its own item. Supply the full inspected commit as `revision`. Example input to `run-manifest record` before dispatch:

```json
{"kind":"opportunity","cycle":"01","item":"cancel-search","mode":"state-machine","area":"search","status":"planned","revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","evidence":"Search completion and cancellation share the active request. Check late completion."}
```

After investigation record the observed disposition. For timing defects, give the cause and supporting observations or references in `diagnosis`. Choose the evidence and assess its sufficiency. Use the event key `case` for this example.

```json
{
  "kind":"opportunity","cycle":"01","item":"cancel-search","mode":"state-machine","area":"search",
  "change_kind":"bugfix",
  "status":"candidate",
  "revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","evidence":"01-reader/evidence/report.md",
  "diagnosis":{
    "evidence":"01-reader/evidence/replay.log shows stale rows only when completion follows cancellation.",
    "cause":"Cancellation leaves the request generation valid, so the completion guard accepts the canceled request."
  }
}
```

| Status | Use | Coverage earned |
| --- | --- | --- |
| `planned` | A question with a concrete signal. | None |
| `candidate` | Actionable finding with supporting evidence. | `investigated` |
| `no_change` | Completed investigation with a supported negative result and explicit limits. | `investigated` |
| `blocked`, `deferred` | Missing prerequisite or insufficient time. Record the reason and resumption condition. | None |
| `improved` | Link the accepted `verification` event key and include the evidence reference. See below. | `improved` |

`"$leader" plan "$run"` lists eligible items in order of first appearance. Set `priority` to `regression` to place a hold. Other priority labels (`critical`, `explore`, `normal`, `marginal`) are optional. Describe impact, confidence and cost in your own terms when useful. The tool does not rank the queue.

- `tip` is the last recorded base or PR head. For `needs_recheck`, revalidate at the confirmed tip and record fresh evidence before selection.
- `holds` lists regression items and blocking review tokens. Only their repairs can be queued. An unlinked blocking token pauses dispatch. A lowered priority, deferral or blockage preserves the hold. Release a regression with a verified, published improvement or a `no_change` event with `resolution` set to `disproved`, current tip `revision` and concrete `evidence`. Resolve review tokens separately. `gaps` retains blocked and deferred work.
- `unpublished` lists independently verified improvements still missing a matching PR. Reconcile publication before proceeding.
- `modes` covers all ten modes. `areas` shows each recorded area by mode. Unexamined pairs are `unexplored`. Coverage preserves the strongest completed result during this run. It never certifies current correctness or replaces fresh baseline checks. Review available [local history](#cycle-notes) separately.

## Independent verification

Before implementation register the decision as a `checklist`. For timing defects, review the [diagnosis](execution.md#timing-diagnosis) and set `confirmed_diagnosis` to the exact current candidate event key. For other work omit both fields. Map each required case to a verifier task key. Optionally use `checks` to carry a finding's trigger, expected outcome and verification method into the briefs. Omit details already clear from the assignment. Writers see the full case list. Verifiers see their own cases. For cases added after dispatch, tell affected workers what changed. Include `requirements` for the case-specific platform, fixture and artifact names. Add cases to the current version without repeating timing fields. A replacement candidate before writer dispatch needs a fresh checklist.

```json
{"kind":"checklist","cycle":"02","item":"cancel-search","parent":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","confirmed_diagnosis":"case","cases":{"cancel":"02-reader"},"checks":{"cancel":"Cancel a search before its reply arrives. Replay both orders and check that stale results stay hidden."},"requirements":{"cancel":{"platform":"desktop","fixture":"clean-search","artifacts":["recording"]}}}
```

The worker commands register each `implement` and `verify` task. After stopping writers, record the integration owner's separate `freeze` with the frozen index and [audited paths, modes and diff digest](execution.md#checkout). The current opportunity version and tree stay fixed for this checklist.

```json
{"kind":"freeze","cycle":"02","item":"cancel-search","parent":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","tree":"cccccccccccccccccccccccccccccccccccccccc","implementer":"02-writer","evidence":"02-writer/evidence/freeze","index":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","paths":["src/search"],"modes":{"src/search":"100644"},"digest":"dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"}
```

Match the observed parent, tree and build from each independent report to its case. For GUI cases use the same platform key in the checklist, result and final operation check. Put version and device details in the fixture or evidence. Record all results including `fail` and `inconclusive`.

```json
{"kind":"result","cycle":"02","case":"cancel","task":"02-reader","parent":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","tree":"cccccccccccccccccccccccccccccccccccccccc","build":"desktop-02","platform":"desktop","fixture":"clean-search","artifacts":{"recording":"02-reader/evidence/cancel.mp4"},"comparison_sha256":"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee","verdict":"pass","evidence":"02-reader/evidence/replay"}
```

For a contradiction, save `evidence` or `finding` with its `item`, `verdict` and `evidence` reference. Inspect it even if another run passes. A `resolution` names the unresolved `previous` event, a later `replacement` key and the agent's `evidence`. Link the same case's subsequent passing result, a current-tip disproof of that item or the published repair proof. Negative evidence after acceptance invalidates that proof. Start a fresh cycle for changed inputs.

No writer in the cycle may verify. After comparing the actual reports against the frozen diff and acceptance criteria, record one passing `verification` before publication. Reference the integration writer and verifier by their task event keys. The candidate opportunity must still reference the current parent. Use a new cycle if an accepted tree needs changes. Reopening an item invalidates its previous proof for further acceptance and review resolution.

Review [operation evidence](product-evidence.md#exercise-the-running-app) first. Include one `app_checks` entry for each affected operation and platform on the verified tree. Use `web`, `desktop`, `simulator` or `device` for affected app paths. For `api`, `cli`, `library`, `service`, `build` or `test`, give a `reason` explaining why that entry point is representative. Record `data` as `real`, `sanitized` or `synthetic`. Synthetic inputs require a nonempty `reason`. The leader checks the report structure on submission. Inspect the underlying evidence personally and compare the observation with the expected result.

In **every mode**, set `user_perceptible` explicitly. A false verdict needs a nonempty `impact_reason` explaining why the user cannot observe the change. For an observable non-GUI change, describe the before and after behavior. For observable GUI changes, require a finished comparison per visual case. Assign visual cases to a verifier with `capture` set to `screenshots` or `recordings`. Use a separate verifier for a different medium or checks without media. Choose case IDs unique even ignoring case and reserve `counterexample` for follow-up evidence.

The verifier runs the [before-after renderer](../../before-after/SKILL.md#auto-maintain-verifier) with the exact task context. Record the SHA-256 of the generated JSON receipt in that case's `result.comparison_sha256`. Copy the entire bundle privately outside Git on the leader. In `verification.comparisons`, map each case to its absolute local `directory` and the parsed `receipt` object. The leader checks the latest passing result, task, receipt bytes, renderer and decoded files. Review content and privacy before approval. Keep all inputs and receipts private.

Only a reviewed prose-only diff may replace `app_checks` with `"prose_only":["README.md","docs/setup.rst"]`. List every changed path relative to the repository root. The leader reads the Git diff between the recorded parent and candidate tree, including deletions and both sides of renames. It accepts only regular, non-executable `.md` and `.rst` paths. Check the content manually. Run the app checks for executable examples, generated inputs or any change that affects the app, even inside a document.

Use the verified `hc` machine name and absolute checkout path from the run inventory. The leader runs Git on that machine with `hc exec`. Keep these command arguments separate from worker reports. Only Git path and mode metadata leaves the VM. For a local Git checkout containing both objects, omit `--prose-vm`. A missing object or mismatched path list blocks the exemption.

```sh
"$leader" run-manifest record "$run" 03-proof --prose-vm "$vm" --prose-repo "$checkout" < prose-proof.json
```

For example, after recording task keys `02-writer` and `02-reader`, replace the empty `receipt` in this template with the full contents of `cancel.mp4.json` and record it as `02-proof`.

```json
{"kind":"verification","cycle":"02","item":"cancel-search","parent":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","candidate":"cccccccccccccccccccccccccccccccccccccccc","verified":"cccccccccccccccccccccccccccccccccccccccc","implementer":"02-writer","verifier":"02-reader","verdict":"pass","evidence":"02-search/evidence/replay",
 "user_perceptible":true,"comparisons":{"cancel":{"directory":"/private/evidence/search","receipt":{}}},
 "app_checks":[{"platform":"desktop","data":"sanitized","steps":"Start a search in a populated workspace and cancel before completion","expected":"The old results stay cleared","observed":"The list remained empty after the request completed","evidence":"02-search/evidence/cancel.mov","verdict":"pass"}]}
```

Use the parent as `revision` when recording an improvement before publication. The later `pr` event must match the accepted parent and tree. If the PR is already recorded, use its head as `revision`. Keep the same cycle, item and proof key.

```json
{"kind":"opportunity","cycle":"02","item":"cancel-search","mode":"state-machine","area":"search","priority":"normal","status":"improved","revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","verification":"02-proof","evidence":"02-search/evidence/replay"}
```

## Replace comparison links

If an attachment expires, authorize the [description edit](publication.md#attachments) for the recorded PR and files. Use only native GitHub attachments. Repeat the [automated attachment checks](product-evidence.md#deliver-to-github) for each replacement. Record a new `media_update` under a unique key. Set `previous` to the original publication key on the first update and the latest accepted update key thereafter. Supply the full confirmed URL map, including unchanged cases.

```json
{"kind":"media_update","cycle":"02","number":42,"previous":"02-pr","reason":"Replaced an expired video link","evidence":"02-search/review/verify-upload","comparison_urls":{"cancel":"https://github.com/user-attachments/assets/comparison-v2"}}
```

The leader checks the repository, PR number, recorded head and attachment check results before saving. Failed updates leave the last accepted link intact. Reuse an identical event key and payload after interruption. Never edit the journal, create a duplicate PR or replace the verified commit to repair media. Run `check-stack` again before continuing.

## Stack inspection

`check-stack` checks the GitHub-rendered PR body for one visible attachment per approved case under its [comparison heading](publication.md#attachments). Embed PNG or animated WebP as an image. Use a playable link or video element for MP4. Match the exact approved URL, including query parameters. Hidden comments and code samples do not count.

Run `"$leader" check-stack "$run"` before selecting work, after recording a publication and at wrap-up. It uses read-only `gh` calls against the explicit host and repository. Compare the original target's live SHA with the tested base, review each parent and tree, and inspect the reported checks and review URLs. An empty check list or pending check is inconclusive. This inspection does not apply patches, grant approval or change GitHub.

Each PR's `checks` list retains one entry per GitHub check run or status context, including repeated names. Read `name`, `status` and `url` together. The status uses the conclusion when available. Missing names and links are null.

GitHub check results are observations. They do not enter `errors` or `blocking`. Assess whether to investigate, wait or continue based on risk, time and user instructions. A versioned `failure_token` can link a confirmed regression to its repair. Preserve verification, review and stack integrity checks.

When `upstream_moved` is true, reuse an applicable review if `reviewed_upstream` is true and the scope still matches. Otherwise assess the target changes against the stack and the pending candidate. Record an `upstream` event with `cycle`, the tested `base`, current `tip`, live `upstream`, `decision` and supporting `evidence`. Before the first PR, `tip` equals `base`.

- Use `unrelated` when the changes cannot affect this work. Name the changed areas and explain why they are independent. A path comparison alone can miss shared contracts. Reuse the decision as the tip grows while the baseline, target SHA and scope remain applicable. No merge simulation or extra tests are required for this decision.
- Use `hold` for a conflict, a relevant failure or unresolved impact. If a new candidate depends on a previously unrelated change, record the hold before publication.
- Use `continue` after the [comparison](execution.md#checkout) and relevant checks resolve the risk. Set `merged_tree` to the merged tree SHA and `conflict` to false. This result applies only to the exact baseline, tip and target SHA.

If the target moves again, record its impact before publication. Review the incremental changes if the earlier assessment still covers the rest. Keep working on independent tasks. A target update never excuses a changed PR head, parent branch, dependency or failed verification.

A nonzero exit requires attention. Inspect stderr on API failures. For each new or edited issue comment, review or inline comment, read the actual thread. Record a `triage` event with its exact `token`, `decision` and rationale. Choose `blocking` for a serious unresolved risk, `deferred` for independent follow-up, `dismissed` for a disproved concern or `addressed` with verification evidence. For `blocking`, include the repair opportunity's `item`. If the risk was recorded first, repeat `blocking` with the same token and the item once identified. A blocking token cannot be redirected or deferred. Clear it using `addressed` with the linked repair's published `verification` key, or `dismissed` with current tip `revision` and disproof `evidence`. Resolve identity drift before any further publication.

Use `refresh` only without an active stack. For `resume`, first establish inclusion, a tested baseline and the active `authorization` event key with the `resume` action. Check open dependencies and the actual merge with [upstream](execution.md#checkout). Recording the event checks live PR states, open dependencies on the merged tip branch, the current target SHA and outstanding blockers. An identical retry reuses the recorded event. After recovery, run a fresh stack inspection before dispatch.

## VM tasks

[Install and verify the complete helper bundle](execution.md#preflight) before dispatch. The bundle contains Python modules used by the entry points. Keep leader state and credentials local.

Set `vm` to the absolute VM path of `vm.py`. Use the canonical absolute path of the private VM run directory, owned by the VM user with mode 0700. Use a fresh task name for each assignment.

```sh
task=$("$vm" scratch-manager create "$vm_run_dir" 01-probe)
"$vm" run-isolated "$task" source "$cli" graph create --graph sample
"$vm" run-isolated "$task" source "$cli" server stop --graph sample
"$vm" run-isolated "$task" source "$cli" server list --output json
```

The leader records the returned task path before dispatch. Use `$task/work` for disposable clones, generated files and private case directories. Retain reports, captures, portable recipes and frozen packs in `$task/evidence`. Keep the integration checkout, recovery checkpoints and other tasks outside disposable work.

For verification that needs a source checkout, `"$vm" scratch-manager clone "$task" "$checkout" "$parent"` clones a local VM checkout with no files checked out and no shared Git objects. It returns the fresh checkout path and rejects an unexpected HEAD. Follow the [candidate protocol](candidate-tree.md#materialize-for-the-fresh-verifier) there.

For a [reusable build](candidate-tree.md#reuse-a-build), use a trusted immutable output directory and set `source` to the frozen tree ID. Include all build-affecting inputs. Obtain the expected key from the reviewed producer record. Declare `uses` for any producer scratch needed by a consumer and retain it through consumer exit. A cache key verifies the copy against declared inputs. It cannot establish how the original was built.

For a build or an immutable dependency cache prepare `inputs.json` with nonempty fingerprints for `source`, `lock`, `toolchain`, `platform` and `configuration`, including any relevant SDK. Run `"$vm" cache-key "$cache" < inputs.json` on the trusted original. Use its `key` and the current input fingerprints in `"$vm" scratch-manager seed "$task" "$cache" "$key" deps < inputs.json`. This checks paths, modes, bytes and inputs and verifies the private copy. Symlinks and special files are ineligible.

Create disposable compiler caches with `"$vm" scratch-manager cache "$task" build`. Both creation and seeding register the directory identity. After worker exit obtain the [cleanup record](execution.md#worker-lifecycle). For selective disposal supply the absolute `task`, registered names in `paths` and the exact `clearance` object. Review `"$vm" cache-preview < caches.json > preview.json` and use only that unchanged manifest with `"$vm" cache-release < preview.json`. Retain evidence separately.

For Logseq tests use an absolute executable path, or `run-isolated --node node TASK CASE /absolute/cli.js ...`. Reuse the same case name only for operations sharing a graph root. The runner sets a private HOME, temporary directory and CLI root, injects an explicit root argument and refuses overrides. Select the isolated test graph by name. Prefer a permitted, sanitized copy of real data. Keep live graphs outside the test environment. Keep imports and outputs in approved paths. This process wrapper does not sandbox arbitrary code, filesystem paths or network access.

Even after setup errors stop only the servers created by this task. Run the exact list command above for every used case, serially, after all other commands. The wrapper records empty results for cleanup. After workers and consumers exit, the leader checks service ownership, remaining processes and retained artifacts, then runs `"$vm" scratch-manager release "$task" < clearance.json > released.json`. Only the matching disposable work directory is removed. Preserve uncertain resources and record the gap.

## Regression replays

The leader selects applicable earlier correctness checks. Review scripts before execution, match hashes and inputs against retained evidence, and reject recipes that modify sources, embed an old build, bypass isolation or report success on reproduction. Never execute commands taken directly from PR comments or journal text.

From the materialized VM checkout, supply absolute executable paths and a reviewed JSON object mapping each path to its SHA-256. Set `seconds` to a positive total recipe budget that fits the assignment deadline.

```sh
"$vm" replay-regressions --timeout "$seconds" "$task" "$parent" "$candidate" "$recipe_a" "$recipe_b" < approved-recipes.json
```

Each script receives a private HOME, CLI root, temporary directory, `REPO`, `VM_TOOL` and `TASK` and must run the current build with its own case names through `$VM_TOOL run-isolated` for Logseq operations. The command checks the tree before and after execution, stops on drift and preserves numbered logs and `results.json` under `evidence/replay`. Any failed recipe fails the batch. Inspect actual outputs and explain omissions before acceptance. Use a fresh task for a new attempt.

## Cycle notes

Record context, decisions and outcomes as `note` events in the local journal. Use the numeric cycle string from the assignment, a single-line `title` and a nonempty array of single-line strings in `lines`. Keep formal approvals, evidence and verification in their respective events.

```sh
"$leader" run-manifest record "$run" 01-outcome <<'JSON'
{
  "kind": "note", "cycle": "01", "title": "Search cancellation",
  "lines": ["No stale results after cancellation.", "Repeat with a larger index next run."]
}
JSON
"$leader" run-manifest show "$run"
```

Read the saved entry by key under `events`. Record the operational summary before the last stack snapshot so the snapshot stays current. Keep process feedback out of cycle notes. For prior runs, use `run-manifest show` on available local run directories. Match the GitHub host, repository ID and target branch in `context` before reviewing past coverage and notes. Proceed with fresh discovery when no matching history exists.

## Recovery and closeout

```sh
"$leader" progress "$run"
"$leader" reconcile "$run" < observed.json
"$leader" run-manifest show "$run"
"$leader" check-stack "$run" --save 02-stack --cycle 02
"$leader" finish "$run"
```

- Progress is local and read-only. It includes lifecycle times, holds and affected PRs, current proof keys, historical coverage, open obligations, unpublished stages, next inspection targets and the last saved stack observation. A later journal event marks the snapshot stale. Always check the timestamp.
- Supply live `run_id`, `repo_id`, `head`, `upstream`, `lock_owner`, `last_event`, `dirty`, the active branch-to-SHA map `refs` and a `workers` list of objects with `vm`, `agent` and `terminal`. Match each worker's machine name, terminal name and full address against `hc ls --json`. For example, use `{"vm":"vm1","agent":"reader01","terminal":"vm1/t3"}`. Use the live target SHA for `upstream`. If it differs from the baseline, check that the recorded assessment still covers it. Reconcile differences and uncertain writes against the actual checkout, transcript and service readbacks. Verify VM tools separately.
- Compare the final saved target SHA with the tested baseline. If they differ, run [`operations.py upstream`](execution.md#checkout) against the final tip or reuse a comparison for those exact revisions. Check for conflicts and shared dependencies. Run relevant checks for affected behavior. Report the revisions, merge result, tests run and residual risk. If the latest target is unavailable or changes again, state which revision you checked and what remains unknown.
- Review the final saved `stack.prs` once. For each observed head, compare `check_status`, raw `checks`, `required` and `missing_checks`. Inspect failure details as needed. Report confirmed failures separately from checks still pending, missing, canceled or otherwise inconclusive. Attribute a delay to runner capacity only with supporting evidence such as a job annotation. Give the affected PR, check and remaining risk. A successful `finish` exit says nothing about CI success.
- Check the saved branch order, comparison links, pending requests, gaps and any missing or stale observations. An outstanding worker, open discovery interval or uncertain operation prevents a release record. Inspect the final checkout and [unlock](execution.md#checkout) only when reconciled. The leader reports the stop reason and remaining risks.
