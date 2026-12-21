#!/bin/sh
set -eu
umask 077
unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE

fail() {
    echo "$*" >&2
    exit 1
}

require_oid() {
    case "$1" in ''|*[!0-9a-f]*) fail "Expected a full Git object ID." ;; esac
    test "${#1}" -eq "$oid_length" || fail "Expected a full Git object ID."
}

working_tree() (
    export GIT_INDEX_FILE="$1"
    git read-tree "$2" &&
    git add -A -- . &&
    git write-tree
)

check_staged_paths() {
    python3 - "$parent" "$1" "$candidate" <<'PY'
import subprocess
import sys

def changed(a, b):
    output = subprocess.check_output(["git", "diff", "--no-renames", "--ignore-submodules=none",
                                      "--name-only", "-z", a, b, "--"])
    return set(output.split(b"\0")) - {b""}

parent, staged, candidate = sys.argv[1:]
overlap = changed(parent, staged) & changed(staged, candidate)
if overlap:
    sys.exit(f"Reconcile staged and working changes before freezing: {sorted(overlap)!r}")
PY
}

require_clean() {
    test "$(git write-tree)" = "$candidate" || fail "Index differs from candidate."
    git diff --no-ext-diff --no-textconv --ignore-submodules=none --quiet "$candidate" --
    extras=$(git ls-files --others --exclude-standard)
    test -z "$extras" || fail "Unexpected files: $extras"
}

action=${1:?expected freeze, materialize, check, stage or confirm}
parent=${2:?expected parent commit}
test "$(git rev-parse --show-toplevel)" = "$(pwd -P)" || fail "Run from checkout root."
head=$(git rev-parse HEAD)
oid_length=${#head}
require_oid "$parent"
if test "$action" != confirm; then
    test "$head" = "$parent" || fail "Parent changed."
fi
candidate=${3:?expected tree ID or new freeze directory}
if test "$action" != freeze; then require_oid "$candidate"; fi

case "$action" in
    freeze)
        test "$#" = 3 || fail "freeze PARENT NEW_DIRECTORY"
        scratch=$3
        case "$scratch" in /*) ;; *) fail "Use an absolute directory." ;; esac
        mkdir "$scratch"
        scratch=$(cd "$scratch" && pwd -P)
        case "$scratch/" in "$(pwd -P)/"*) rmdir "$scratch"; fail "Freeze outside checkout." ;; esac
        frozen_index=$(git write-tree)
        candidate=$(working_tree "$scratch/candidate.index" "$frozen_index")
        check_staged_paths "$frozen_index"
        test "$(git write-tree)" = "$frozen_index" || fail "Index changed during freeze."
        git diff --no-ext-diff --no-textconv --ignore-submodules=none --submodule=short \
            --full-index --binary "$parent" "$candidate" -- > "$scratch/review.diff"
        printf '%s\n' "$candidate" "^$parent" | git pack-objects --stdout --revs > "$scratch/candidate.pack"
        printf 'Candidate tree %s\nIndex tree %s\n' "$candidate" "$frozen_index"
        ;;
    materialize)
        test "$#" = 4 || fail "materialize PARENT TREE PACK"
        files=$(find . -mindepth 1 -maxdepth 1 ! -name .git -print)
        test -z "$files" && test -z "$(git ls-files)" || fail "Use a fresh no-checkout clone."
        git index-pack --stdin < "$4"
        git read-tree "$candidate"
        git checkout-index --all
        git add -A -- .
        require_clean
        ;;
    check)
        test "$#" = 3 || fail "check PARENT TREE"
        require_clean
        ;;
    stage)
        test "$#" = 5 || fail "stage PARENT TREE VERIFIED FROZEN_INDEX"
        test "$candidate" = "$4" || fail "Verifier tree mismatch."
        require_oid "$5"
        scratch=$(mktemp -d)
        trap 'rm -f "$scratch/index" "$scratch/index.lock"; rmdir "$scratch"' EXIT
        current=$(working_tree "$scratch/index" "$5")
        test "$current" = "$candidate" || fail "Worktree changed after freeze."
        test "$(git write-tree)" = "$5" || fail "Index changed after freeze. Preserving staged work."
        check_staged_paths "$5"
        git read-tree -i -m "$5" "$candidate"
        require_clean
        ;;
    confirm)
        test "$#" = 4 || fail "confirm PARENT VERIFIED COMMIT"
        require_oid "$4"
        test "$head" = "$4" || fail "Unexpected HEAD."
        test "$(git show -s --format=%P "$4")" = "$parent" || fail "Unexpected commit parent."
        test "$(git rev-parse "$4^{tree}")" = "$candidate" || fail "Unexpected commit tree."
        require_clean
        ;;
    *) fail "Unknown candidate action." ;;
esac
