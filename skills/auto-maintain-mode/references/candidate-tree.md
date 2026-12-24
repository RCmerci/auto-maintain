# Freeze and verify one Git tree

Use [verify-candidate.sh](../scripts/verify-candidate.sh) from the [verified VM tools](run-tools.md#vm-tasks). Set `verify` to its absolute path. Run from the relevant checkout root with a fail-fast shell. Stop on any failure. Use full object IDs and pass expected values independently of the candidate pack.

## Freeze before verification

The integration owner stops writers, confirms HEAD is the recorded parent, resolves conflicts and compares staged, unstaged and untracked paths with the approved scope. Reconcile differences between staged and working content. The script seeds a private index from the actual staged tree, including force-added ignored files. It overlays working changes and stops when a staged path has a conflicting working version. Reconcile both versions before retrying in a fresh directory. Set `freeze` to a **new** absolute directory inside retained evidence outside the checkout.

```sh
set -eu
"$verify" freeze "$parent" "$freeze"
```

Run [operations.py audit](execution.md#checkout). The leader reviews the entire `review.diff` including modes, deletions and submodule revisions. Record the parent, printed candidate and index tree IDs, reviewed paths and artifact location before dispatch. Only a tree equal to the parent's tree qualifies as `no_change`. Block unexpected paths, missing content or unresolved submodules. Keep `candidate.pack` private. It contains source objects in addition to the parent. Transfer it only between authorized VMs when necessary.

## Materialize for the fresh verifier

Use a fresh, empty `git clone --no-checkout` in disposable work with the same object format and HEAD at the parent. Set `pack` to the absolute path of the private pack. Build from the materialized files. A build that fetches HEAD alone tests the parent.

```sh
set -eu
"$verify" materialize "$parent" "$candidate" "$pack"
```

Resolve required submodule and large-file payloads at their pinned revisions. Keep outputs outside the checkout. Exercise the affected interface from this tree. For changes affecting an app, build and [exercise the running app](product-evidence.md#exercise-the-running-app). Record the actual build identity and observations. Run the assigned checks and [prior regression recipes](run-tools.md#regression-replays). After testing, confirm HEAD, index tree, working files, submodules and absence of unexpected untracked files.

```sh
set -eu
"$verify" check "$parent" "$candidate"
```

Report the observed tree, parent SHA and evidence. Never change the integration checkout. A changed candidate requires a new freeze and fresh verifier. Parent drift requires a new baseline.

## Publish only the accepted pair

Issue an explicit [commit permit](publication.md#one-operation) to a fresh VM publisher. The executor checks the remote parent, audits the exact paths and diff digest, runs `verify-candidate.sh stage`, commits with normal hooks, then runs `confirm`. Unexpected staged work or a changed checkout stops publication. Preserve the work for review.

For [split publication](../SKILL.md#publication-plan), stop the VM publisher after commit readback. The authorized leader fetches the original commit into a private bare repository. Both routes require an exact parent, commit, tree and reviewed binary diff. Send each receipt to the leader before the next action. Keep the checkout locked until closeout.
