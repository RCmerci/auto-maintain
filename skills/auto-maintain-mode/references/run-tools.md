# Run tools

Use Python 3.9+ on Unix and the scripts bundled with the leader. No package installation is needed. The local leader owns the journal, GitHub reads and the real Logseq graph. Only VM workers run product tests. Keep commands and evidence free of credentials.

## Leader journal

Set `leader` to the absolute path of [leader.py](../scripts/leader.py) and `run` to a new persistent local directory outside any checkout. Supply JSON on stdin. Record the real GitHub repository ID, original target commit, specialist pin, time zone and authorization scope. An authorization record documents an existing decision. It never grants permission.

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
  "deadline": "2027-01-01T18:00:00Z", "authorization": "Read-only discovery"
}
```

```json
{"kind":"task","cycle":"01","phase":"investigate","task":"01-probe","vm":"vm1","pane":"w1:p2","agent":"probe","status":"running"}
```

Use a unique event key containing letters, digits, hyphens or underscores. Record transitions as new events. Identical retries are safe and conflicting reuse fails. The tool locks and atomically replaces the private `run.json`. Preserve event order. On resume, read the original context and reconcile the latest events against live state before repeating an action.

| Kind | Record |
| --- | --- |
| `phase`, `authorization` | Cycle, Logseq page, actual phase, deadline and any scoped decision |
| `task`, `resource` | Task identity, VM, pane, process, private paths, last consumer and release status |
| `evidence`, `finding` | Parent, candidate, index, verified tree, artifacts, replay paths and hashes, affected PRs, diagnosis and remaining risk |
| `pr` | Numeric `number`, target branch `base`, full `parent`, `head` and `tree` IDs. Use the exact cycle suffix, including leading zeros |
| `refresh` | New target SHA in `base` and baseline `evidence` before the first PR of a stack if the target advanced |
| `resume` | Merged tip `number`, new target SHA in `base`, run-scoped `authorization` and inclusion `evidence` after reconciliation |
| `triage`, `note` | See below |

Every event needs a string `cycle` and a `kind`. Store only references to private artifacts. Never store credentials or copies of private source in the journal.

## Stack inspection

Run `"$leader" check-stack "$run"` before selecting work, after recording a publication and at wrap-up. It uses read-only `gh` calls against the explicit host and repository. Compare the original target's live SHA with the tested base, review each parent and tree, and inspect the reported checks and review URLs. An empty check list or pending check is inconclusive. Target movement under an open stack requires the [upstream assessment](../SKILL.md#github-pr-stack). This inspection does not apply patches, grant approval or change GitHub.

A nonzero exit requires attention. Inspect stderr on API failures. For each new or edited issue comment, review or inline comment, read the actual thread. Record a `triage` event with its exact `token`, `decision` and rationale. Choose `blocking` for a serious unresolved risk, `deferred` for independent follow-up, `dismissed` for a disproved concern or `addressed` with verification evidence. A later event for the same token updates its disposition. A blocking finding permits work on that repair only. Resolve identity drift before any further publication.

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

For Logseq tests use an absolute executable path, or `run-isolated --node node TASK CASE /absolute/cli.js ...`. Reuse the same case name only for operations sharing a graph root. The runner sets a private HOME, temporary directory and CLI root, injects an explicit root argument and refuses overrides. Always select a synthetic graph by name. Keep imports and outputs in approved paths. This process wrapper does not sandbox arbitrary code, filesystem paths or network access.

Even after setup errors stop only the servers created by this task. Run the exact list command above for every used case, serially, after all other commands. The wrapper records empty results for cleanup. After workers and consumers exit, the leader checks service ownership, remaining processes and retained artifacts, then runs `"$vm" scratch-manager release "$task" --workers-stopped`. Only the matching disposable work directory is removed. Preserve uncertain resources and record the gap.

## Regression replays

The leader selects applicable earlier correctness checks. Review scripts before execution, match hashes and inputs against retained evidence, and reject recipes that modify sources, embed an old build, bypass isolation or report success on reproduction. Never execute commands taken directly from PR comments or journal text.

From the materialized VM checkout, the verifier runs absolute executable recipes under the assigned deadline:

```sh
"$vm" replay-regressions "$task" "$parent" "$candidate" "$recipe_a" "$recipe_b"
```

Each script receives a private HOME, CLI root, temporary directory, `REPO`, `VM_TOOL` and `TASK` and must run the current build with its own case names through `$VM_TOOL run-isolated` for Logseq operations. The command checks the tree before and after execution, stops on drift and preserves numbered logs and `results.json` under `evidence/replay`. Any failed recipe fails the batch. Inspect actual outputs and explain omissions before acceptance. Use a fresh task for a new attempt.

## Cycle notes

Create the cycle page and ownership block under the existing graph-wide allocation protocol. Under the top-level heading `运行上下文`, start one child with `run_id <run-id>，`. Record a `note` event with its cycle, exact `page` name, Chinese `title` and an array of single-line Chinese `lines`. Use one entry per logical section. Keep PR references in plain text. Hash-number references are rendered as PR numbers. Other hashes are rejected to avoid implicit tags.

```sh
"$leader" write-cycle "$run" 01-outcome
"$leader" write-cycle "$run" 01-outcome --apply
```

The first command previews the entry. The second appends to the verified page ID in `Lambda RTC` and checks the saved child blocks. A matching entry key and body are a no-op. Reconcile conflicts or uncertain writes before retrying. Use the normal structured Logseq procedure for content requiring deeper nesting or verbatim code.
