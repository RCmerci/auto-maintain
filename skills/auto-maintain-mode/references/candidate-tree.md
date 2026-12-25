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

When a check needs source files or a new build, use a fresh, empty `git clone --no-checkout` in disposable work with the same object format and HEAD at the parent. Set `pack` to the absolute path of the private pack. Build from the materialized files. A build that fetches HEAD alone tests the parent.

```sh
set -eu
"$verify" materialize "$parent" "$candidate" "$pack"
```

Resolve required submodule and large-file payloads at their pinned revisions. Keep outputs outside the checkout. Exercise the affected interface from this tree. For changes affecting an app, [exercise the running app](product-evidence.md#exercise-the-running-app). Record the actual build identity and observations. Run the assigned checks and [prior regression recipes](run-tools.md#regression-replays). After testing, confirm HEAD, index tree, working files, submodules and absence of unexpected untracked files.

```sh
set -eu
"$verify" check "$parent" "$candidate"
```

## Reuse a build

For the same frozen tree, a verifier can use an existing build instead of cloning and compiling again. Prefer this for another scenario on the same app. Rebuild if the build process itself is under test, the project requires it, or provenance is uncertain.

- Have an independent verifier establish the link between the frozen source and the output. Record the tree, relevant dependency and toolchain fingerprints, target, configuration, build command and output digest in retained evidence. A writer's claim or a matching filename alone cannot establish this link.
- Give consumers the approved build reference and digest. Each verifier checks those inputs against its assignment, verifies the actual bytes and confirms the running build identity. For eligible directories use [private copies](run-tools.md#vm-tasks). Keep mutable caches, simulator state, databases and fixtures separate. Reset any shared test device between uses.
- Reuse only what still matches. A changed fixture may require a new replay on the same binary. Changed source or build inputs require a new build. Each verifier records its own observations. Report a mismatch before relying on the output.

Report the observed tree, parent SHA and evidence. Never change the integration checkout. A changed candidate requires a new freeze and fresh verifier. Parent drift requires a new baseline.

## Publish only the accepted pair

Issue an explicit [commit permit](publication.md#one-operation) to a fresh VM publisher. The executor checks the remote parent, audits the exact paths and diff digest, runs `verify-candidate.sh stage`, commits with normal hooks, then runs `confirm`. Unexpected staged work or a changed checkout stops publication. Preserve the work for review.

For [split publication](../SKILL.md#publication-plan), stop the VM publisher after commit readback. The authorized leader fetches the original commit into a private bare repository. Both routes require an exact parent, commit, tree and reviewed binary diff. Send each receipt to the leader before the next action. Keep the checkout locked until closeout.
