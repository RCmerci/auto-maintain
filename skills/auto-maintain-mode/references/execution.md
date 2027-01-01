# Preflight and worker execution

Set `tools` to the trusted leader scripts directory, `leader` to its `leader.py` and `run` to the private journal directory. On the VM use the separately verified helper directory. Use `umask 077`. Commands with JSON input read one object on stdin. Replace sample paths and identifiers with the observed values. Never paste a report into a shell.

## Preflight

| Command | Agent supplies | Observation |
| --- | --- | --- |
| `operations.py clock` | `duration` and optional absolute `started_at` | UTC start and deadline |
| `operations.py target` | An explicit `url` or checkout `repo`, optional `branch` | Host, canonical repository, numeric ID, target branch, full base and reported push permission |
| `operations.py leader-identity` | Target `host` on the leader | Active GitHub login, numeric ID and commit email for both roles |
| `operations.py probe` | `repo`, `commands`, readable `paths`, optional `min_bytes` and target `context` | Command paths, versions, digests, space, identity, signing, fetch access, permissions, rules and separate attachment flags |
| `operations.py deploy` or `remote-check` | Connected `hc` machine name `vm` and canonical new or existing `directory` | Compared helper files and executable modes |
| `operations.py install` or `inspect-tools` | Private local `directory` and, for inspection, the recorded `files` map as `expected` | Local installation or comparison |

```sh
printf '%s\n' '{"duration":"1h30m"}' | "$tools/operations.py" clock
printf '%s\n' '{"url":"https://github.com/owner/repo"}' | "$tools/operations.py" target
printf '%s\n' '{"repo":"/vm/checkout","commands":["git","python3"],"paths":["/vm/checkout"],"min_bytes":1000000}' | "$tools/operations.py" probe
```

Use the same confirmed target on all hosts. Run probes only on known executables that accept `--version`. Supply `context` from the [journal](run-tools.md#leader-journal) to check remote access. Compare tool and environment observations with the recorded inventory on dispatch and recovery. A null field is unknown. Check GitHub permissions and attachment flags on the leader. The VM needs only Git read access and local commit capability for publication. Never probe with a write.

Prepare specialists separately using the [pinned workspace protocol](../SKILL.md#worker-skills). Install the VM helpers outside the checkout. Recheck the original deployment request before dispatch. Keep leader files on the leader. Verify the machine in `hc machine ls` and use the same name in the deployment request and assignment. The leader uses `hc exec --on` to install and check the files.

Example `approved-vm.json` for a private run directory on `vm1`:

```json
{"vm":"vm1","directory":"/vm/run/tools"}
```

```sh
"$tools/operations.py" deploy < approved-vm.json
"$tools/operations.py" remote-check < approved-vm.json
```

## Checkout

Use `operations.py` on the VM with `repo` set to the absolute checkout root and `context` from the journal. Supply the expected `head` and current `branch` independently. Preserve an existing or divergent checkout.

1. `inspect` reads identity, branch, head, index tree and dirty status. `lock` requires a clean baseline and creates a sibling lock with the run and checkout identity.
2. `begin` adds `cycle` and a fresh external `output` directory. It checkpoints before creating `auto-maintain/<run_id>/<cycle>` at the expected parent. Inspect a pre-existing branch before deciding what to do. Discovery uses no branch.
3. `checkpoint` takes `repo`, `output` and the full `include` list of non-ignored untracked files. It preserves HEAD, branch, index tree, both binary patches and included files. If unrelated files exist, stop and isolate the checkout.
4. [Freeze](candidate-tree.md#freeze-before-verification), inspect the diff and run `audit` with `repo`, `parent`, `tree` and the complete `paths` list, including both ends of renames. The default expected mode is `100644`. Declare deviations in `modes` by path, including `deleted` or `160000`. For mode `160000`, include `gitlinks` mapping each submodule path to the approved full object ID in the audit and freeze. Supply `excluded_digests` for private media. Reuse the resulting `digest` to require the same full binary diff. Check the actual submodule inputs separately.
5. `upstream` takes `repo`, `base`, `upstream` and `tip` with local Git objects. Inspect both changed-path sets, intersections, tree IDs and the non-publishing merge result. Run representative tests separately.
6. `unlock` takes the confirmed `head`, `branch`, `tree`, `context`, `repo` and the non-null `release` object from [finish](run-tools.md#recovery-and-closeout). Recheck the latest journal key and live ownership first. Never remove a lock by name alone.

## Timing diagnosis

Decide whether event order changes the outcome. Revisit that judgment when new evidence changes the explanation. A callback alone does not establish a timing defect.

For timing defects, explain the cause on the current parent and cite the evidence that distinguishes it from other explanations. Choose the method that fits the failure. A deterministic replay, a trace with several outcomes or a focused [probe](worker-protocol.md#scope-experiments-explicitly) can all help. Keep investigating or defer if the cause remains unclear.

Record the diagnosis on the [candidate](run-tools.md#opportunities-and-coverage). Confirm its event key on the checklist. If the diagnosis changes before implementation starts, replace the candidate and register a fresh checklist in the same cycle. After writer dispatch, preserve the old assignment and use a fresh cycle for a replacement candidate. Extra cases can extend a current checklist without changing its diagnosis.

Use the same `cycle` and `item` on every writer task, including manually recorded tasks. The worker brief reads the confirmed diagnosis from the journal. Never supply timing fields on a task or override the decision when adding cases.

## Worker lifecycle

For concurrent investigation and implementation on one VM, inspect both disjoint checkouts with `operations.py inspect` before dispatch. Pass each returned `checkout_identity` unchanged in its assignment alongside the canonical `repo` path. The leader checks the path, device and inode. Keep the checkout stable until its workers exit.

Create a [private task](run-tools.md#vm-tasks) first. Select the specialist for the assigned question. A verifier can use a different mode from the writer. Choose resources, allowed paths, evidence and a task deadline within the user’s time limit. Treat the wrap-up estimate as guidance. Read [assignment guidance](worker-protocol.md#compose-the-brief). Use `worker brief` to preview, then `worker start` with the same explicit assignment on the leader.

```json
{
  "task":"01-reader","cycle":"01","phase":"investigate","mode":"state-machine","item":"cancel-search",
  "vm":"vm1","agent":"reader01",
  "workspace":"/vm/run/worker-skills/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "directory":"/vm/run/tasks/01-reader","repo":"/vm/checkout","poteto":"/vm/skills/poteto-mode",
  "deadline":"2027-01-01T13:25:00Z","paths":[],"leases":["vm1-fixture-search"],
  "recipes":{"trace":"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"},
  "goal":"Trace cancellation while a request completes.",
  "scope":"Read only. Run am-run trace on the private fixture and inspect its recording in evidence.",
  "app":"Use the approved desktop test profile. Record the visible state after cancellation.",
  "capture":"recordings","acceptance":"Report the trace, build, actual effects, limitations and private paths."
}
```

For each entry in `recipes`, install a leader-reviewed executable at `<vm_run_dir>/recipes/NAME` and replace the sample value with its lowercase SHA-256. Keep that directory private. The [pi guard](worker-protocol.md#enforce-tool-permissions) accepts only exact calls such as `am-run trace`. The dispatcher verifies the file and runs it without arguments in the task's `work/` with `TASK`, `REPO`, `VM_TOOL`, a private home, CLI root and temporary directory. Example executable for a read-only source inventory:

```sh
#!/bin/sh
set -eu
git -C "$REPO" ls-files -- src
```

Omit recipes for plain file inspection. Assign separate recipes for builds, probes, replay or captures. Reserve `freeze` and `commit` for the built-in operations.

```sh
"$leader" worker "$run" brief < assignment.json
"$leader" worker "$run" start < assignment.json
"$leader" observe "$run" --changes-only
"$leader" observe "$run" --task 01-reader --deploy approved-vm.json
"$leader" worker "$run" status < assignment.json
```

- `baseline` and `publish` have no specialist. `investigate` needs an eligible item at the current revision. `implement` and `verify` need the matching checklist. Only implementers receive nonempty relative product `paths`. Express shared resources as exclusive `leases` with stable IDs. Give each verifier an independent identity. Captures are `none`, `screenshots` or `recordings` on an assigned app operation.
- Choose a unique `agent` name of 1 to 32 characters. Start with a lowercase letter or digit. The remaining characters can also include hyphens and underscores. The leader serializes capacity checks and launches. A VM can have up to four live terminals.
- `worker start` records intent before launching pi in the assigned workspace with `hc run --bg --on`. It records the full address in `terminal` (for example, `vm1/t3`) and checks the worker identity and [pi guard](worker-protocol.md#enforce-tool-permissions) before sending the brief once with `hc send --if idle`. Only `started: true` confirms the pi turn. Investigations record discovery intervals. If launch fails or acknowledgement is lost, inspect `hc ls --json`, the terminal, the saved brief and the journal before continuing. Never resend on an uncertain result.
- Use `hc wait vm1/t3` with the recorded address when waiting for a worker. Bound the wait with `--timeout` in seconds. Inspect the status and transcript before accepting results.
- `observe` checks the live `hc` inventory and previews the last 600 characters per running task after skipping blank lines and horizontal rules. Archives retain the original text. Use `--deploy` only for tasks on the machine named in the deployment request. This optional check verifies the remote tools and reports free bytes, recent evidence names and unconfirmed case markers. `--changes-only` compares status and transcript with the last archived observation. Explicit VM facts remain visible. Live reads never advance the journal. Both `observe` and `worker status` report the `complete`, `how` and `why` fields from `hc read --json --lines 200`. While pi is working, blocked or reporting an error, the screen may omit history.
- Review the report, paths, private services and last consumers. Then archive final status once using the assignment or a JSON object with just the task key. Read the saved transcript. Skip extra status refreshes before close. Each successful `worker status` read records a separate observation. Identical transcripts share one archive file. Declare dependencies in `uses` at dispatch.
- Run `"$leader" close-task "$run" 01-reader` after reviewing a complete archive from a done or idle worker. Closeout reads the same terminal again. Both reads must be complete and the text must match the reviewed archive exactly. The leader sends `ctrl+d` and verifies a clean exit before removing the terminal with `hc rm`.
- If the change needs review, the worker stays open and the command exits nonzero with a `review_required` JSON object on stdout. Compare the private files at `previous` and `transcript`, then review changed evidence. After review, repeat the same command with `--reviewed-sha256` set to the returned digest. A further change requires another review. Never pipe a digest directly into a retry or use an error response as clearance. Retain the work directory while consumers need it.
- After checking empty service inventories and consumer exits, run `"$leader" close-task "$run" 01-reader --services-empty > clearance.json`. Add `--consumer TASK` for each additional consumer. The command checks all declared and recorded consumers before stopping the worker. If the clearance response was lost, inspect the journal and VM state. While cleanup is pending, repeating the same command returns the same clearance. Never repeat VM deletion on the strength of a clearance alone.
- Transfer clearance privately to the VM for [scratch release](run-tools.md#vm-tasks). Review the VM response and run `"$leader" record-release "$run" 01-reader < receipt.json`. Only the matching VM receipt closes the outstanding release. If recording was interrupted or its acknowledgement was lost, resubmit the identical receipt. The leader completes any missing journal entry without repeating the VM operation. Device cleanup stays with the assigned operator.
