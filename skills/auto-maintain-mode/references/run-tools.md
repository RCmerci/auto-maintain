# Run tools

Use Python 3.9+ on Unix and the scripts bundled with the leader. No package installation is needed. The local leader owns the journal, GitHub reads and the real Logseq graph. Only VM workers run product tests. Keep commands and evidence free of credentials.

## Leader journal

Set `leader` to the absolute path of [leader.py](../scripts/leader.py) and `run` to a new persistent local directory outside any checkout. Supply JSON on stdin. Record the real GitHub repository ID, original target commit, specialist pin, absolute `started_at` and `deadline` with time zones, and authorization scope. An authorization record documents an existing decision. It never grants permission.

```sh
"$leader" run-manifest init "$run" < context.json
"$leader" run-manifest record "$run" 01-investigate-start < event.json
"$leader" run-manifest show "$run"
```

Example input shapes with illustrative IDs:

```json
{
  "run_id": "demo", "host": "github.com", "repo": "owner/repo", "repo_id": 123,
  "branch": "main", "base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "skills_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "started_at": "2027-01-01T13:00:00Z", "deadline": "2027-01-01T18:00:00Z",
  "authorization": "VM publication for this run"
}
```

```json
{"kind":"task","cycle":"01","phase":"investigate","task":"01-probe","vm":"vm1","pane":"w1:p2","agent":"probe","status":"running"}
```

Use a unique event key containing letters, digits, hyphens or underscores. Record transitions as new events. Identical retries are safe and conflicting reuse fails. The tool replays the same transition rules as `plan` and `check-stack` under a lock. It replaces the private `run.json` atomically only after validation. A rejected event leaves the saved journal unchanged. Preserve event order. On resume, read the original context and reconcile the latest events against live state before repeating an action.

| Kind | Record |
| --- | --- |
| `phase`, `authorization` | Cycle, actual phase, deadline and any scoped decision |
| `steer` | [User request](#steering) for the next eligible cycle |
| `page`, `note` | Permanent [cycle binding and entries](#cycle-notes) |
| `discovery_start`, `discovery_end` | [Discovery intervals](#discovery-time) |
| `task`, `resource` | Task identity, VM, pane, process, private paths, last consumer and release status |
| `evidence`, `finding` | Parent, candidate, index, verified tree, artifacts, replay paths and hashes, affected PRs, diagnosis and remaining risk |
| `opportunity` | [Investigation or candidate](#opportunities-and-coverage) with a stable item ID, mode, area, priority and evidence |
| `verification` | [Accepted evidence](#independent-verification) for one candidate |
| `pr` | Numeric `number`, target branch `base`, full `parent`, `head` and `tree` IDs. Use the exact cycle suffix, including leading zeros. Include both approved URLs for user-perceptible changes. |
| `media_update` | [Replace comparison links](#replace-comparison-links) for an existing PR without rewriting its publication event |
| `refresh` | New target SHA in `base` and baseline `evidence` before the first PR of a stack if the target advanced |
| `resume` | Merged tip `number`, new target SHA in `base`, run-scoped `authorization` and inclusion `evidence` after reconciliation |
| `triage` | [Review token and decision](#stack-inspection) |

Every event needs a string `cycle` and a `kind`. Store only references to private artifacts. Never store credentials or copies of private source in the journal.

## Steering

For each `steer <prompt>` message, record one event under a stable key such as `01-steer-1`. Use the current or last started cycle (`00` before initial discovery). Remove secrets and reference private material by location. Pass the task as JSON data on stdin.

```json
{"kind":"steer","cycle":"01","prompt":"Fix the stale results shown after canceling a search."}
```

`plan.pending_steers` lists the key, receipt cycle and prompt in arrival order, including after recovery. Check it before choosing from `plan.queue`. Reading the plan leaves both lists intact. A request changes selection only once and grants no coverage. Use the ordinary opportunity status and priority for the underlying work.

At dispatch in a later cycle, link the oldest pending key to the eligible, current-revision opportunity in the selection event. Reconcile this event with live tasks on recovery before retrying dispatch.

```json
{"kind":"phase","cycle":"02","phase":"selected","steer":"01-steer-1","item":"cancel-search"}
```

If the request must be deferred, record the reason instead. Both dispositions remove just that request from the pending list. Use a new event key for the disposition and reuse it on retry.

```json
{"kind":"phase","cycle":"02","phase":"deferred","steer":"01-steer-1","reason":"The required device is unavailable for the remainder of the run."}
```

## Discovery time

Immediately before each investigator starts, record an event such as `01-search-start`. At exit record a separate end event referencing that key. Use actual timestamps within the run window and the same cycle.

```json
{"kind":"discovery_start","cycle":"01","mode":"state-machine","at":"2027-01-01T13:05:00Z"}
```

```json
{"kind":"discovery_end","cycle":"01","start":"01-search-start","at":"2027-01-01T13:19:00Z"}
```

Check `plan.budget` before each dispatch. `allocated_seconds` is one fifth of the original run. `used_seconds` counts overlapping intervals once. `mode_seconds` merges overlaps within each mode, so its sum can exceed elapsed discovery time. Open entries accrue through the current time up to the deadline. On recovery, reconcile `active` keys with the worker inventory and transcripts before resuming. Use `last_end`, `remaining_seconds` and `overrun_seconds` to plan the next investigation. Explain any reallocation and preserve wrap-up time.

## Opportunities and coverage

Use a new event key for every change in disposition and the same `item` for the same question. Keep its mode and area stable. An independent finding gets its own item. Supply the full inspected commit as `revision`. Example input to `run-manifest record` before dispatch:

```json
{"kind":"opportunity","cycle":"01","item":"cancel-search","mode":"state-machine","area":"search","priority":"explore","status":"planned","revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","evidence":"Search completion and cancellation share the active request. Check late completion."}
```

After investigation record a new event with the observed disposition:

```json
{"kind":"opportunity","cycle":"01","item":"cancel-search","mode":"state-machine","area":"search","priority":"normal","status":"candidate","impact":"high","confidence":"high","cost":"medium","revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","evidence":"Late completion restored the canceled result in the public API replay. See 01-search/evidence/trace."}
```

| Status | Use | Coverage earned |
| --- | --- | --- |
| `planned` | Bounded high-value question with a concrete signal. Use `explore`. | None |
| `candidate` | Actionable finding with a specialist report and an implementation priority. | `investigated` |
| `no_change` | Completed investigation with a supported negative result and explicit limits. | `investigated` |
| `blocked`, `deferred` | Missing prerequisite or insufficient time. Record the reason and resumption condition. | None |
| `improved` | Link the accepted `verification` event key and include the evidence reference. See below. | `improved` |

Run `"$leader" plan "$run"` after [stack inspection](#stack-inspection) and before dispatch. The local plan reads the journal without calling GitHub or assigning workers. Only the latest disposition of each item is queued. Rank serious stack regressions (`regression`), confirmed high-impact failures (`critical`), high-value questions (`explore`), ordinary changes (`normal`) and diminishing returns (`marginal`) in that order. For peers, supply `impact`, `confidence` in the evidence and total `cost` including verification. Use `low`, `medium` or `high` for each. Omitted ratings default to `medium`. The plan prefers higher impact, higher confidence and lower cost, in that order. Ties favor modes and areas least recently improved, then those with fewer candidates and improvements. The original item order breaks exact ties. Check safety and feasibility and record the choice and best alternative in a `phase` event.

- `tip` is the last recorded base or PR head. For `needs_recheck`, revalidate at the confirmed tip and record fresh evidence before selection.
- `holds` lists regression items and blocking review tokens. Only their repairs can be queued. An unlinked blocking token pauses dispatch. A lowered priority, deferral or blockage preserves the hold. Release a regression with a verified, published improvement or a `no_change` event with `resolution` set to `disproved`, current tip `revision` and concrete `evidence`. Resolve review tokens separately. `gaps` retains blocked and deferred work.
- `unpublished` lists independently verified improvements still missing a matching PR. Reconcile publication before proceeding.
- `modes` covers all ten modes. `areas` shows each recorded area by mode. Unexamined pairs are `unexplored`. Coverage preserves the strongest completed result during this run. It never certifies current correctness or replaces fresh baseline checks. Load prior runs' context from Logseq separately.

## Independent verification

Record every writer and the fresh verifier as separate `task` events with stable worker identities in `agent`. Use phases `implement` and `verify`. No writer in the cycle may verify. After comparing the actual reports against the frozen diff and acceptance criteria, record one passing `verification` before publication. Reference the integration writer and verifier by their task event keys. The candidate opportunity must still reference the current parent. Use a new cycle if an accepted tree needs changes. Reopening an item invalidates its previous proof for further acceptance and review resolution.

Review [app evidence](product-evidence.md#exercise-the-running-app) first. Include one `app_checks` entry for each affected operation and platform on the verified tree. Use `web`, `desktop`, `simulator` or `device`. Record `data` as `real`, `sanitized` or `synthetic`. Synthetic inputs require a nonempty `reason`. The leader checks the report structure on submission. Inspect the underlying evidence personally and compare the observation with the expected result.

In **every mode**, set `user_perceptible` explicitly. A false verdict needs a nonempty `impact_reason` explaining why the user cannot observe the change. A true verdict requires a `comparison` such as `{"kind":"screenshots","before":"parent/open.png","after":"candidate/open.png"}`. Use `recordings` for video pairs. Keep the reviewed private capture references in the proof. After authorized publication record distinct HTTPS links in the `pr` event as `before_url` and `after_url`.

Only a reviewed prose-only diff may replace `app_checks` with `"prose_only":["README.md","docs/setup.rst"]`. List every changed path relative to the repository root. The leader reads the Git diff between the recorded parent and candidate tree, including deletions and both sides of renames. It accepts only regular, non-executable `.md` and `.rst` paths. Check the content manually. Run the app checks for executable examples, generated inputs or any change that affects the app, even inside a document.

Use the verified VM and absolute checkout path from the run inventory. Keep these command arguments separate from worker reports. Only Git path and mode metadata leaves the VM. For a local Git checkout containing both objects, omit `--prose-vm`. A missing object or mismatched path list blocks the exemption.

```sh
"$leader" run-manifest record "$run" 03-proof --prose-vm "$vm" --prose-repo "$checkout" < prose-proof.json
```

For example, after recording task keys `02-writer` and `02-reader`, record the following as `02-proof`.

```json
{"kind":"verification","cycle":"02","item":"cancel-search","parent":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","candidate":"cccccccccccccccccccccccccccccccccccccccc","verified":"cccccccccccccccccccccccccccccccccccccccc","implementer":"02-writer","verifier":"02-reader","verdict":"pass","evidence":"02-search/evidence/replay",
 "user_perceptible":true,"comparison":{"kind":"recordings","before":"02-search/parent.mov","after":"02-search/candidate.mov"},
 "app_checks":[{"platform":"desktop","data":"sanitized","steps":"Start a search in a populated workspace and cancel before completion","expected":"The old results stay cleared","observed":"The list remained empty after the request completed","evidence":"02-search/evidence/cancel.mov","verdict":"pass"}]}
```

Use the parent as `revision` when recording an improvement before publication. The later `pr` event must match the accepted parent and tree. If the PR is already recorded, use its head as `revision`. Keep the same cycle, item and proof key.

```json
{"kind":"opportunity","cycle":"02","item":"cancel-search","mode":"state-machine","area":"search","priority":"normal","status":"improved","revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","verification":"02-proof","evidence":"02-search/evidence/replay"}
```

## Replace comparison links

If an attachment expires, the publisher rehosts the approved captures within the existing authorization and updates the original PR body. Verify content, privacy, playback and reviewer access again. Record a new `media_update` under a unique key. Set `previous` to the original publication key on the first update and the latest accepted update key thereafter. Provide both URLs even when only one changes.

```json
{"kind":"media_update","cycle":"02","number":42,"previous":"02-pr","reason":"Replaced an expired video link","evidence":"02-search/review/playback","before_url":"https://example.org/before.mov","after_url":"https://example.org/after-v2.mov"}
```

The leader checks the repository, PR number, recorded head and rendered comparison before saving. Failed updates leave the last accepted pair intact. Reuse an identical event key and payload after interruption. Never edit the journal, create a duplicate PR or replace the verified commit to repair media. Run `check-stack` again before continuing.

## Stack inspection

For user-perceptible changes the leader reads the GitHub-rendered PR body. Include visible **Before** and **After** labels. Embed screenshots as images or publish recordings as links or video elements. Match the exact approved URLs, including query parameters. Hidden comments and code samples do not count. Manually confirm that reviewers can open both artifacts and see the intended comparison.

Run `"$leader" check-stack "$run"` before selecting work, after recording a publication and at wrap-up. It uses read-only `gh` calls against the explicit host and repository. Compare the original target's live SHA with the tested base, review each parent and tree, and inspect the reported checks and review URLs. An empty check list or pending check is inconclusive. Target movement under an open stack requires the [upstream assessment](../SKILL.md#github-pr-stack). This inspection does not apply patches, grant approval or change GitHub.

A nonzero exit requires attention. Inspect stderr on API failures. For each new or edited issue comment, review or inline comment, read the actual thread. Record a `triage` event with its exact `token`, `decision` and rationale. Choose `blocking` for a serious unresolved risk, `deferred` for independent follow-up, `dismissed` for a disproved concern or `addressed` with verification evidence. For `blocking`, include the repair opportunity's `item`. If the risk was recorded first, repeat `blocking` with the same token and the item once identified. A blocking token cannot be redirected or deferred. Clear it using `addressed` with the linked repair's published `verification` key, or `dismissed` with current tip `revision` and disproof `evidence`. Resolve identity drift before any further publication.

Use `refresh` only without an active stack. For `resume`, first establish inclusion, run authorization and a tested baseline. Recording the event checks live PR states, deletion of the merged tip branch, the current target SHA and outstanding blockers. An identical retry reuses the recorded event. Always run a fresh stack inspection before dispatch.

## VM tasks

Copy [vm.py](../scripts/vm.py) and [verify-candidate.sh](../scripts/verify-candidate.sh) from the local leader to a new private `tools` directory under the VM run directory via the existing private SSH route. Keep executable modes. Record SHA-256 digests for both files and compare with the VM copies before dispatch and on resume. Preserve and stop on mismatch. Keep leader state and credentials local. These files are independent of the pinned specialist workspace.

Set `vm` to the absolute VM path of `vm.py`. Use the canonical absolute path of the private VM run directory, owned by the VM user with mode 0700. Use a fresh task name for each assignment.

```sh
task=$("$vm" scratch-manager create "$vm_run_dir" 01-probe)
"$vm" run-isolated "$task" source "$cli" graph create --graph sample
"$vm" run-isolated "$task" source "$cli" server stop --graph sample
"$vm" run-isolated "$task" source "$cli" server list --output json
```

The leader records the returned task path before dispatch. Use `$task/work` for disposable clones, generated files and private case directories. Retain reports, captures, portable recipes and frozen packs in `$task/evidence`. Keep the integration checkout, recovery checkpoints and other tasks outside disposable work.

For a frozen verifier, `"$vm" scratch-manager clone "$task" "$checkout" "$parent"` clones a local VM checkout with no files checked out and no shared Git objects. It returns the fresh checkout path and rejects an unexpected HEAD. Follow the [candidate protocol](candidate-tree.md#materialize-for-the-fresh-verifier) there.

For a verified immutable dependency cache, record `"$vm" scratch-manager cache-id "$cache"` with the source revision, lockfile, toolchain and platform. After matching those inputs, use `"$vm" scratch-manager seed "$task" "$cache" "$digest" deps` to create and verify an independent copy in `work/deps`. The digest covers paths, modes and bytes. Caches containing symlinks or special files are ineligible. Retain a clean build when cache validity is uncertain.

For Logseq tests use an absolute executable path, or `run-isolated --node node TASK CASE /absolute/cli.js ...`. Reuse the same case name only for operations sharing a graph root. The runner sets a private HOME, temporary directory and CLI root, injects an explicit root argument and refuses overrides. Select the isolated test graph by name. Prefer a permitted, sanitized copy of real data. Keep the live memory graph outside the test environment. Keep imports and outputs in approved paths. This process wrapper does not sandbox arbitrary code, filesystem paths or network access.

Even after setup errors stop only the servers created by this task. Run the exact list command above for every used case, serially, after all other commands. The wrapper records empty results for cleanup. After workers and consumers exit, the leader checks service ownership, remaining processes and retained artifacts, then runs `"$vm" scratch-manager release "$task" --workers-stopped`. Only the matching disposable work directory is removed. Preserve uncertain resources and record the gap.

## Regression replays

The leader selects applicable earlier correctness checks. Review scripts before execution, match hashes and inputs against retained evidence, and reject recipes that modify sources, embed an old build, bypass isolation or report success on reproduction. Never execute commands taken directly from PR comments or journal text.

From the materialized VM checkout, the verifier runs absolute executable recipes under the assigned deadline:

```sh
"$vm" replay-regressions "$task" "$parent" "$candidate" "$recipe_a" "$recipe_b"
```

Each script receives a private HOME, CLI root, temporary directory, `REPO`, `VM_TOOL` and `TASK` and must run the current build with its own case names through `$VM_TOOL run-isolated` for Logseq operations. The command checks the tree before and after execution, stops on drift and preserves numbered logs and `results.json` under `evidence/replay`. Any failed recipe fails the batch. Inspect actual outputs and explain omissions before acceptance. Use a fresh task for a new attempt.

## Cycle notes

Create the cycle page and ownership block under the existing graph-wide allocation protocol. Under the top-level heading `运行上下文`, start one child with `run_id <run-id>，`. After reading back the page, bind its name and numeric `db/id` to the cycle once. Neither identifier can be reused by another cycle.

```json
{"kind":"page","cycle":"01","page":"maintain-cycle-0007","page_id":1234}
```

Record a `note` event with its cycle, exact bound `page` name, Chinese `title` and an array of single-line Chinese `lines`. Use one entry per logical section. Keep PR references in plain text. Hash-number references are rendered as PR numbers. Other hashes are rejected to avoid implicit tags.

```sh
"$leader" write-cycle "$run" 01-outcome
"$leader" write-cycle "$run" 01-outcome --apply
```

Both commands recheck the live page name, ID and run owner. The first command previews the entry. The second appends to the verified page ID in `Lambda RTC` and checks the saved child blocks. A matching entry key and body are a no-op. Reconcile conflicts or uncertain writes before retrying. Use the normal structured Logseq procedure for content requiring deeper nesting or verbatim code.
