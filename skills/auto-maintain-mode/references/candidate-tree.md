# Freeze and verify one Git tree

Use [verify-candidate.sh](../scripts/verify-candidate.sh) from the [verified VM tools](run-tools.md#vm-tasks). Set `verify` to its absolute path. These shell examples are for the leader or approved recipes. A guarded implementer uses `am-run freeze` to create `evidence/freeze/`. Run from the relevant checkout root with a fail-fast shell. Stop on any failure. Use full object IDs and pass expected values independently of the candidate pack.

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

### Reuse across frozen candidates

A fresh verifier can reuse a single executable when only reviewed documentation or test files changed. Keep the same parent, maintenance item, build inputs, and output bytes. Rebuild if the project packages those files, derives a version from the candidate tree, or has an uncertain dependency.

1. Before the first build, review the exact tracked files the build ignores. Record them in `non_build`. Omit anything uncertain. Include every harness and fixture in `tests` under stable names.
2. On the materialized checkout, run `verification.py build-inputs < request.json` before and after the check. Save matching outputs. Use absolute, canonical paths for the checkout, executable, and test inputs. The following request illustrates the format.

```json
{
  "root": "/vm/tasks/01-reader/work/repo",
  "parent": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "tree": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "non_build": {"guide.md": "docs", "tests/example.sh": "test"},
  "artifact": "/vm/tasks/01-reader/work/bin/app",
  "tests": {"example": "/vm/tasks/01-reader/work/repo/tests/example.sh"},
  "inputs": {
    "platform": "macOS-arm64",
    "target": "cli",
    "command": "make cli",
    "dependencies": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "configuration": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "toolchain": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
    "environment": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
  }
}
```

3. Replace the sample fingerprints with SHA-256 digests of the actual resolved dependencies, configuration, toolchain, and relevant environment. Include lockfiles, generated inputs, and SDK versions. Keep secrets out of the manifest. The helper checks the tree and hashes tracked entries, test files, and executable bytes. Inspect the build logs to confirm provenance.
4. In the original [case result](run-tools.md#recording-observations), include the returned `build_manifest` and use its `build` digest as the result's `build`. Retain a private copy of that executable.
5. For the next freeze, assign a fresh verifier and a new checklist. Cover changed tests, edited instructions, and any affected contracts. For a guide-only correction, replay its example and check links and help. For a test edit, run the changed test and its affected cases. A changed application still needs [operation checks](product-evidence.md#exercise-the-running-app).
6. Materialize the new tree. Repeat step 2 with current inputs and the private executable copy. Supply the original passing result's `build_manifest` as `previous`. A mismatch in build inputs, reviewed paths, or executable bytes requires a rebuild. The helper lists changed document paths, test paths, and test input names in `recheck`.
7. Record a fresh observation for each current case. Include the current `build_manifest`, the original result key in `reused_from`, and a short `impact` explaining the reduced scope. Map every entry in `recheck` to a case on the new checklist, for example `"recheck": {"guide.md": "example"}`. The journal checks the source result and still requires new passing evidence on the final tree.

## Publish only the accepted pair

Issue an explicit [commit permit](publication.md#one-operation) to a fresh VM publisher. The executor checks the remote parent, audits the exact paths and diff digest, runs `verify-candidate.sh stage`, commits with normal hooks, then runs `confirm`. Unexpected staged work or a changed checkout stops publication. Preserve the work for review.

Stop the VM publisher after commit readback. The authorized leader fetches the original commit into a private bare repository. The leader verifies an exact parent, commit, tree and reviewed binary diff. Send each receipt to the leader before the next action. Keep the checkout locked until closeout.
