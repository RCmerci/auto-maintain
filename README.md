# auto-maintain

[Auto Maintain Mode](skills/auto-maintain-mode/SKILL.md) coordinates time-boxed repository maintenance from a local agent session. Read-only discovery explores risks across the repository. Each verified change opens a ready-for-review GitHub PR unless it qualifies for a [review repair on the same PR](skills/auto-maintain-mode/references/publication.md#append-a-review-repair). The leader’s active GitHub CLI account supplies both Git author and committer. The next PR targets the preceding PR's branch. The leader never merges the stack.

The agent decides what to investigate, what counts as evidence, whether to accept a change and which actions the user authorized. Scripts execute explicit requests, enforce constraints and preserve observations. Start with the [operator guide](skills/auto-maintain-mode/references/run-tools.md) and the [operation inventory](docs/operations.md).

## Install the leader and analyzer

Use the skill directory recognized by your agent. Set `skills_dir` to its absolute path, then run the commands below from the repository root. If your agent loads skills from a checkout, point it at this repository's `skills/` directory instead. Keep the analyzer, leader and `before-after` directories together in the checkout. The analyzer imports leader scripts. For visual evidence, the leader verifies receipts with the same version of `before-after` as the VM.

The examples use `$skill-name`. Use your agent's invocation syntax. Resolve bundled files relative to the loaded `SKILL.md`.

```sh
: "${skills_dir:?Set skills_dir to your agent skills directory}"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/auto-maintain-mode" "$skills_dir/"
ln -s "$PWD/skills/auto-maintain-analyze" "$skills_dir/"
```

Use [Auto Maintain Analyze](skills/auto-maintain-analyze/SKILL.md) with a private run directory from any leader. Session ID lookup requires a local Codex transcript. The analyzer traces token use, elapsed time and avoidable blocking to specific auto-maintain rules or tools. It leaves the source run and skill untouched.

The analyzer automatically compares against the latest eligible earlier snapshot on the same repository and branch. Use `$auto-maintain-analyze --history` to list snapshots, `$auto-maintain-analyze <session-id> --baseline <older-id>` to choose a baseline, or `$auto-maintain-analyze --compare <older-id> <newer-id>` to compare saved profiles without the original logs. Comparisons use the same elapsed time from each start, match completed tasks by phase and mode, and omit rates with incomplete evidence. Refresh active runs after completion.

## Compare screenshots and recordings

Auto Maintain provisions the [Before & After skill](skills/before-after/SKILL.md) on worker VMs. Workers capture and render one comparison per visual case. The leader verifies each receipt and publishes only approved outputs. Both hosts need `uv` and Pillow for visual evidence, plus FFmpeg and ffprobe for video. For standalone use, link it from the repository root.

```sh
: "${skills_dir:?Set skills_dir to your agent skills directory}"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/before-after" "$skills_dir/"
```

Use `$before-after` to compare two UI states as a PNG, MP4, or animated WebP. On a dedicated Cua macOS guest, [record the display with Spacesd](skills/before-after/references/spacesd.md). Keep captures outside the checkout.

## Local state

Each host uses its absolute `XDG_STATE_HOME`. An unset, empty or relative value falls back to `$HOME/.local/state`. Use a canonical directory outside the checkout. Keep the same state root for the lifetime of a run, including retries.

| Data | Path under the state root |
| --- | --- |
| [Leader journal](skills/auto-maintain-mode/references/run-tools.md#leader-journal) and Analyzer input | `auto-maintain/runs/<run_id>/run.json` |
| Publication receipt on the host that performed the action | `auto-maintain/publications/<fingerprint>/receipt.json` |
| Analyzer profiles | `auto-maintain-analyze/history.sqlite3` |

The tools use only these locations. They do not migrate existing files. Reconcile pending writes before changing the state root.

## Prerequisites

- Use Python 3.9+ and Git on both Unix hosts. The leader needs an authenticated GitHub CLI with `gh api --paginate --slurp` support for read-only stack inspection.
- Install herdr-core (`hc`) on the leader and worker VMs. Read `hc --skill` and check `hc machine ls` for a connected, verified VM. Use its machine name for deployment and worker assignments.
- The VM runs pi workers with an isolated checkout and `poteto-mode` including its `worker.md`. The VM publisher only commits locally. The [local leader](skills/auto-maintain-mode/SKILL.md#publication-plan) privately fetches the verified commit and performs all GitHub updates with its own `gh` and active login.
- Before discovery, the leader [pins the specialist skills](skills/auto-maintain-mode/SKILL.md#worker-skills) from GitHub in a separate pi workspace for each run on each VM. Resuming a run reuses the recorded commit. Check the prerequisites for the [selected mode](skills/auto-maintain-mode/references/discovery.md#select-a-mode) on the VM.
- [Exercise the affected interface](skills/auto-maintain-mode/references/product-evidence.md#exercise-the-running-app). Use the running app for app behavior. For non-GUI work, verify the actual CLI, API, service, build or test path. For approved captures, the leader needs `gh pr create --attach` or `gh pr edit --attach` for the selected operation and `curl` for readback. [Attach media to the PR description](skills/auto-maintain-mode/references/publication.md#attachments) only. Keep captures outside all Git repositories.

## Run

Use `$auto-maintain-mode <duration> [repo-url]`. Run inside the target checkout to use its `origin`, or supply a GitHub URL from any directory.

```text
$auto-maintain-mode 5hours
$auto-maintain-mode 1h https://github.com/OWNER/REPO
```

The [explicit URL takes precedence](skills/auto-maintain-mode/SKILL.md#target-repository). The duration is an upper bound. The leader stops early when there is no worthwhile work and reports PRs in merge order.

The leader shares process improvements only in the final chat reply. It saves cycle notes and the operational summary in the [private local journal](skills/auto-maintain-mode/references/run-tools.md#cycle-notes) at `$run/run.json`. Keep the run directory outside the checkout for recovery and future reviews. Store [temporary helpers](skills/auto-maintain-mode/references/run-tools.md#temporary-helpers) under `$run/tmp/helpers/`. Use `leader.py observe "$run"` for live worker updates and [metrics](skills/auto-maintain-mode/references/run-tools.md#metrics) for elapsed time and token estimates.

### During a run

Send either [chat command](skills/auto-maintain-mode/SKILL.md#in-run-chat-commands) in the same agent conversation. The leader replies and immediately continues the current work.

| Message | Effect |
| --- | --- |
| `progress` | Summarize time remaining, current work, verified results, PRs, blockers and what comes next. |
| `steer <prompt>` | Prioritize the requested task in the next eligible cycle. For example, `steer Fix stale results after canceling a search.` |

The leader reconciles requests with the user's latest intent, dependencies and mandatory stack repairs. The original deadline and verification requirements stay in effect.

## How work is selected

[Discovery](skills/auto-maintain-mode/references/discovery.md) starts with questions about real workflows. A lifecycle review can uncover invalid transitions, and a benchmark can show that a proposed optimization is unnecessary. Both count as investigations. The leader balances discovery, implementation and verification against the remaining time.

Use [leader.py plan](skills/auto-maintain-mode/references/run-tools.md#opportunities-and-coverage) to inspect the current queue, discovery time spent, blocking reviews, unpublished improvements and coverage by mode and area. The leader chooses what to pursue and which specialist fits each task. A testing specialist can verify a bugfix.

The writer chooses focused checks. The leader [allocates verification work](skills/auto-maintain-mode/references/worker-protocol.md#choose-verification-work) according to risk and project requirements. Independent verifiers can [reuse a verified build](skills/auto-maintain-mode/references/candidate-tree.md#reuse-a-build) with separate test state. A blocking finding prompts the leader to decide which remaining checks still help.

## Operation and recovery

For timing-dependent issues, [confirm the cause](skills/auto-maintain-mode/references/execution.md#timing-diagnosis) using evidence that explains the failure. The leader decides whether a CI result warrants waiting, investigating or continuing independent work. Report failures and incomplete checks at wrap-up.

The [run tools](skills/auto-maintain-mode/references/run-tools.md) validate journal entries and check the PR stack. Before selecting another change, inspect reviews and prioritize regressions introduced by earlier PRs. Keep the tested baseline when the target advances independently. [Record the impact](skills/auto-maintain-mode/references/run-tools.md#stack-inspection) and revisit it when the work overlaps. At closeout, check the final stack against the latest target and report dependencies, tests and unresolved risks.

On the VM, isolate each task's disposable work from its evidence. Use the [candidate script](skills/auto-maintain-mode/references/candidate-tree.md) for every change. Replay relevant earlier scenarios and check the destination's identity, content and resolved references for data transfers. Confirm private test servers have stopped before reclaiming work.

## Test the protocols

Install `uv`, FFmpeg with libx264 and ffprobe. Run `uv run --no-project skills/before-after/scripts/compare.py --help` once to cache Pillow. Run `python3 -B -m unittest discover -s tests` from the repository root. The offline tests exercise isolation, replay drift, recovery, stack inspection and local cycle notes using temporary Git repositories and local bare remotes. Test doubles stand in for GitHub, attachment downloads, and `hc`. No account, active VM or external publication is required.
