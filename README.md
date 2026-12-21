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
- A verified Herdr VM needs an isolated checkout, `poteto-mode` with its `worker.md`, and GitHub access to push cycle branches and open PRs.
- See the [10 specialist skills and pstack mappings](docs/worker-modes.md). The VM needs the selected specialist and the pstack skills it uses. With no applicable specialist, the run stops after read-only discovery and reports the gap.
- For visual bug fixes and performance comparisons, see [product evidence](skills/auto-maintain-mode/references/product-evidence.md). Shared media needs an authorized upload destination accessible to reviewers.

## Run

In a new Codex session in the target repository, enter the duration as the only argument.

```text
$auto-maintain-mode 5hours
```

The duration is an upper bound. The leader stops early when there is no worthwhile work, records each cycle in Logseq, and reports the PRs in merge order.
