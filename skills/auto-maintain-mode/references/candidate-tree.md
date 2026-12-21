# Freeze and verify one Git tree

The leader binds acceptance to the confirmed stack parent commit and candidate tree. Record the integration checkout's index tree separately to protect staged work. Use full object IDs. Send the applicable steps to the integration owner, verifier, and publisher. Stop on any failed command or identity mismatch.

## Freeze before verification

The integration owner waits for all writes to stop. In the isolated cycle checkout, confirm HEAD is the parent, resolve all conflicts, and review staged, unstaged, and untracked paths against the approved change. Reconcile any differences between staged and working content. Exclude unrelated work before freezing. Use a new private scratch directory outside the checkout.

From the checkout root, with `parent` set to the recorded SHA and `scratch` to an absolute directory, run in a fail-fast shell.

```sh
set -eu
unset GIT_INDEX_FILE
test "$(git rev-parse HEAD)" = "$parent"
frozen_index=$(git write-tree)
candidate=$(
  export GIT_INDEX_FILE="$scratch/candidate.index"
  git read-tree "$parent" &&
  git add -A -- . &&
  git write-tree
)
test "$(git write-tree)" = "$frozen_index"
printf 'Candidate tree %s\nIndex tree %s\n' "$candidate" "$frozen_index"
git diff --no-ext-diff --no-textconv --ignore-submodules=none --submodule=short --stat "$parent" "$candidate" --
git diff --no-ext-diff --no-textconv --ignore-submodules=none --submodule=short --binary "$parent" "$candidate" -- > "$scratch/review.diff"
printf '%s\n' "$candidate" "^$parent" | git pack-objects --stdout --revs > "$scratch/candidate.pack"
```

The private index captures additions, modifications, deletions, and file modes without changing the normal index. Use the same diff options for every review, including split publication. Check all paths and submodule revisions against the approved scope. Missing files, unresolved submodule content, or extra changes block verification. Only a candidate equal to the parent's tree qualifies as `no_change`.

The leader records the pair, `frozen_index`, reviewed scope, and artifact location on the cycle page before dispatch. Pass the recorded index ID to the publisher. Keep the pack private. It contains private source objects needed in addition to the parent. Transfer it only between authorized VMs when needed. If a snapshot cannot be reproduced, stop.

## Materialize for the fresh verifier

Use a new disposable Git checkout in scratch with the same object format, the parent commit available, HEAD at that parent, and **no files checked out**. Pass the expected IDs independently of the pack. Run from its root with the absolute path to the private pack.

```sh
set -eu
unset GIT_INDEX_FILE
test "$(git rev-parse HEAD)" = "$parent"
git index-pack --stdin < "$pack"
git read-tree "$candidate"
git checkout-index --all
git add -A -- .
tested=$(git write-tree)
test "$tested" = "$candidate"
```

Run checks on these materialized files. A build that fetches HEAD alone would test the parent. Resolve required submodules or large-file payloads at their pinned revisions before testing. Keep test outputs in scratch. After testing, confirm source integrity and inspect new untracked paths.

```sh
set -eu
unset GIT_INDEX_FILE
test "$(git rev-parse HEAD)" = "$parent"
test "$(git write-tree)" = "$candidate"
git diff --no-ext-diff --no-textconv --ignore-submodules=none --quiet "$candidate" --
git ls-files --others --exclude-standard
```

Report the observed tree ID, parent SHA, and evidence. Never change the integration checkout.

## Publish only the accepted pair

The leader compares the reported IDs with the frozen pair and checks the evidence. On edits, freeze again and dispatch a fresh verifier. On parent drift, reestablish the baseline first.

Before publication the publisher confirms the remote base still points to the recorded parent. Keep the integration checkout locked and writers stopped. Recompute the working tree with a fresh private index, then compare the real index with the leader's recorded `frozen_index` immediately before staging. On drift, preserve the index, report the discrepancy and reconcile before freezing again.

```sh
set -eu
unset GIT_INDEX_FILE
test "$(git rev-parse HEAD)" = "$parent"
test "$candidate" = "$verified"
current=$(
  export GIT_INDEX_FILE="$scratch/recheck.index"
  git read-tree "$parent" &&
  git add -A -- . &&
  git write-tree
)
test "$current" = "$verified"
test "$(git write-tree)" = "$frozen_index" || {
  printf 'Index changed after freeze. Preserving staged work.\n' >&2
  exit 1
}
git read-tree -i -m "$frozen_index" "$candidate"
test "$(git write-tree)" = "$verified"
git diff --no-ext-diff --no-textconv --ignore-submodules=none --quiet "$candidate" --
```

Commit that index with normal project hooks, without restaging. Before pushing, check the resulting commit even if the hooks reported success.

```sh
set -eu
test "$(git show -s --format=%P "$commit")" = "$parent"
test "$(git rev-parse "$commit^{tree}")" = "$verified"
```

For [explicitly authorized split publication](../SKILL.md#publication-plan), the VM publisher reports the commit ID and stops before pushing. The local Codex leader fetches the commit into a private bare repository. Match the fetched ID to the publisher's report, repeat the parent and tree checks above against the recorded pair, and compare the diff with the reviewed change. Never recreate the commit locally or transfer the private candidate pack to the host.

On either route, recheck the remote base just before pushing. Push only the verified commit ID to the assigned cycle branch. Read back the PR base and head from GitHub. Require the expected base branch and SHA, the exact pushed commit, and the same parent and tree checks on the remote head. Record the published IDs before advancing. On mismatch, preserve the evidence, halt the stack, and report the discrepancy. Never force-push to resolve it.
