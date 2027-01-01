#!/bin/sh
set -eu
umask 077

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

run_dir=${1:?expected an absolute VM run directory}
sha=${2:?expected the pinned skills commit}
case "$run_dir" in
    /*) ;;
    *) fail "Use an absolute VM run directory." ;;
esac
case "$sha" in
    *[!0-9a-f]*) fail "Invalid skills commit." ;;
esac
test "${#sha}" -eq 40 || fail "Expected a full GitHub commit SHA."

unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
workspace="$run_dir/worker-skills/$sha"
project="$workspace/.pi"
source_url=https://github.com/RCmerci/auto-maintain.git
set -- ':(glob)skills/auto-maintain-*-mode/**' skills/before-after

if ! test -e "$workspace"; then
    mkdir -p "$run_dir/worker-skills"
    staging=$(mktemp -d "$run_dir/worker-skills/.install.XXXXXXXX")
    trap 'rm -rf "$staging"' EXIT
    git init -q "$staging"
    git -C "$staging" fetch -q --depth=1 --no-tags "$source_url" "$sha:refs/auto-maintain/pin"
    git -C "$staging" restore --source="$sha" --staged --worktree -- "$@"
    mkdir "$workspace"
    mv "$staging" "$project"
    trap - EXIT
fi

test -d "$project/.git" || fail "Incomplete worker workspace: $workspace"
cd "$project"
test "$(git rev-parse --verify 'refs/auto-maintain/pin^{commit}')" = "$sha" || fail "Wrong skills commit."
git diff --no-ext-diff --no-textconv --ignore-submodules=none --quiet "$sha" -- "$@" ||
    fail "Modified or missing worker skill in $workspace"
extras=$(git ls-files --others -- skills/)
test -z "$extras" || fail "Unexpected skill files in $workspace"
for skill in skills/auto-maintain-*-mode skills/before-after; do
    test -r "$skill/SKILL.md" || fail "Missing $skill/SKILL.md"
done
guard="$run_dir/tools/worker-guard.js"
if ! test -e extensions && ! test -L extensions; then
    mkdir extensions
    ln -s "$guard" extensions/worker-guard.js
fi
test -d extensions && ! test -L extensions &&
    test "$(ls -A extensions)" = worker-guard.js &&
    test "$(readlink extensions/worker-guard.js)" = "$guard" ||
    fail "Unexpected worker extension in $workspace"
printf '%s\n' "$workspace"
