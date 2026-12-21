# auto-maintain

[Auto Maintain Mode](skills/auto-maintain-mode/SKILL.md) coordinates time-boxed repository maintenance from a Codex chat. Each cycle with verified changes opens one ready-for-review GitHub PR. The next PR targets the preceding PR's branch. The leader never merges the stack.

## Install the leader

From the repository root, link the skill into your Codex skills directory.

```sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/auto-maintain-mode" "$skills_dir/"
```

## Prerequisites

- The leader runs inside Herdr with `herdr`, `herdr-leader-mode`, `logseq-cli`, and `reflect`. The Logseq CLI needs access to the `Lambda RTC` graph.
- A verified Herdr VM runs pi workers with an isolated checkout and `poteto-mode` including its `worker.md`. The VM publisher normally commits, pushes and opens PRs. If only the local Codex host has GitHub write access, [split publication](skills/auto-maintain-mode/SKILL.md#publication-plan) requires explicit user authorization. The VM still creates the commit.
- Before discovery, Codex [pins the specialist skills](skills/auto-maintain-mode/SKILL.md#worker-skills) from GitHub in a separate pi workspace for each run on each VM. Resuming a run reuses the recorded commit. The VM also needs the [pstack skills used by the selected mode](docs/worker-modes.md).
- Every product fix or performance claim needs [product evidence](skills/auto-maintain-mode/references/product-evidence.md), regardless of the selected mode. Shared media needs an authorized upload destination accessible to reviewers.

## Run

In Codex, use `$auto-maintain-mode <duration> [repo-url]`. Run inside the target checkout to use its `origin`, or supply a GitHub URL from any directory.

```text
$auto-maintain-mode 5hours
$auto-maintain-mode 1h https://github.com/OWNER/REPO
```

The [explicit URL takes precedence](skills/auto-maintain-mode/SKILL.md#target-repository). The duration is an upper bound. The leader stops early when there is no worthwhile work and reports PRs in merge order.

In the `Lambda RTC` graph, the leader writes cycle records and the final reflection in Chinese.

## Test the protocols

Run `python3 -B -m unittest discover -s tests` from the repository root. The tests use temporary Git repositories to exercise the documented verification commands and the pi workspace installer without network access.
