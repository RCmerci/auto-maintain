# Freeze and verify one Git tree

Use [verify-candidate.sh](../scripts/verify-candidate.sh) from the [verified VM tools](run-tools.md#vm-tasks). Set `verify` to its absolute path. Run from the relevant checkout root with a fail-fast shell. Stop on any failure. Use full object IDs and pass expected values independently of the candidate pack.

## Freeze before verification

The integration owner stops writers, confirms HEAD is the recorded parent, resolves conflicts and compares staged, unstaged and untracked paths with the approved scope. Reconcile differences between staged and working content. The script seeds a private index from the actual staged tree, including force-added ignored files. It overlays working changes and stops when a staged path has a conflicting working version. Reconcile both versions before retrying in a fresh directory. Set `freeze` to a **new** absolute directory inside retained evidence outside the checkout.

```sh
set -eu
"$verify" freeze "$parent" "$freeze"
```

The leader reviews the entire `review.diff` including modes, deletions and submodule revisions. Record the parent, printed candidate and index tree IDs, reviewed paths and artifact location before dispatch. Only a tree equal to the parent's tree qualifies as `no_change`. Block unexpected paths, missing content or unresolved submodules. Keep `candidate.pack` private. It contains source objects in addition to the parent. Transfer it only between authorized VMs when necessary.

## Materialize for the fresh verifier

Use a fresh, empty `git clone --no-checkout` in disposable work with the same object format and HEAD at the parent. Set `pack` to the absolute path of the private pack. Build from the materialized files. A build that fetches HEAD alone tests the parent.

```sh
set -eu
"$verify" materialize "$parent" "$candidate" "$pack"
```

Resolve required submodule and large-file payloads at their pinned revisions. Keep outputs outside the checkout. Build and [exercise the running app](product-evidence.md#exercise-the-running-app) from this tree for every code change. Record the actual build identity and observations. Run the assigned checks and [prior regression recipes](run-tools.md#regression-replays). After testing, confirm HEAD, index tree, working files, submodules and absence of unexpected untracked files.

```sh
set -eu
"$verify" check "$parent" "$candidate"
```

Report the observed tree, parent SHA and evidence. Never change the integration checkout. A changed candidate requires a new freeze and fresh verifier. Parent drift requires a new baseline.

## Publish only the accepted pair

The publisher confirms the remote base still points to the recorded parent. Keep the integration checkout locked and writers stopped. In that checkout, compare the candidate, verifier's tree and working tree rebuilt from the same frozen index. Check the real index against its recorded tree immediately before staging. Preserve unexpected staged work and stop on drift.

```sh
set -eu
"$verify" stage "$parent" "$candidate" "$verified" "$frozen_index"
```

Commit that index with the normal project hooks, without restaging. Before pushing, check the actual commit, including its sole parent, tree and clean checkout.

```sh
set -eu
"$verify" confirm "$parent" "$verified" "$commit"
```

For [authorized split publication](../SKILL.md#publication-plan), the VM publisher reports the commit ID and stops before pushing. The local Codex leader fetches the original commit into a private bare repository. Match the fetched ID, sole parent and tree to the recorded values. Compare the reviewed change using `git diff --no-ext-diff --no-textconv --ignore-submodules=none --submodule=short --full-index --binary "$parent" "$commit" --`. Never recreate the commit locally or transfer the candidate pack to the host.

On either route, recheck the remote base immediately before pushing. Push only the verified commit ID to the assigned branch. Read back the PR base and head from GitHub. Require the expected base branch and SHA, exact pushed commit, parent and verified tree. Record published IDs before advancing. On mismatch preserve evidence, halt the stack and report the discrepancy. Never force-push.
