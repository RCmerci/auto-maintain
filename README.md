# auto-maintain

[Auto Maintain Mode](skills/auto-maintain-mode/SKILL.md) coordinates time-boxed repository maintenance from a Codex chat. Read-only discovery explores risks across the repository. Each implementation cycle with verified changes opens one ready-for-review GitHub PR. The next PR targets the preceding PR's branch. The leader never merges the stack.

The agent decides what to investigate, what counts as evidence, whether to accept a change and which actions the user authorized. Scripts execute explicit requests, enforce constraints and preserve observations. Start with the [operator guide](skills/auto-maintain-mode/references/run-tools.md) and the [operation inventory](docs/operations.md).

## Install the leader and analyzer

From the repository root, link both skills into your Codex skills directory.

```sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
ln -s "$PWD/skills/auto-maintain-mode" "$skills_dir/"
ln -s "$PWD/skills/auto-maintain-analyze" "$skills_dir/"
```

Use [Auto Maintain Analyze](skills/auto-maintain-analyze/SKILL.md) with `$auto-maintain-analyze <session-id>` or a private run directory. The analyzer traces token use, elapsed time and avoidable blocking to specific auto-maintain rules or tools. It saves one local measurement profile per run under `$XDG_STATE_HOME/auto-maintain-analyze/`, defaulting to `~/.local/state/auto-maintain-analyze/`. It leaves the source run and skill untouched.

The analyzer automatically compares against the latest eligible earlier snapshot on the same repository and branch. Use `$auto-maintain-analyze --history` to list snapshots, `$auto-maintain-analyze <session-id> --baseline <older-id>` to choose a baseline, or `$auto-maintain-analyze --compare <older-id> <newer-id>` to compare saved profiles without the original logs. Comparisons use the same elapsed time from each start, match completed tasks by phase and mode, and omit rates with incomplete evidence. Refresh active runs after completion.

## Prerequisites

- Use Python 3.9+ and Git on both Unix hosts. The leader needs an authenticated GitHub CLI with `gh api --paginate --slurp` support for read-only stack inspection.
- The leader runs inside Herdr with `herdr`, `herdr-leader-mode` and `reflect`.
- A verified Herdr VM runs pi workers with an isolated checkout and `poteto-mode` including its `worker.md`. The VM publisher normally commits, pushes and opens PRs. If only the local Codex host has GitHub write access, [split publication](skills/auto-maintain-mode/SKILL.md#publication-plan) requires explicit user authorization. The VM still creates the commit.
- Before discovery, Codex [pins the specialist skills](skills/auto-maintain-mode/SKILL.md#worker-skills) from GitHub in a separate pi workspace for each run on each VM. Resuming a run reuses the recorded commit. The VM also needs the [pstack skills used by the selected mode](docs/worker-modes.md).
- [Exercise the affected interface](skills/auto-maintain-mode/references/product-evidence.md#exercise-the-running-app). Use the running app for app behavior. For non-GUI work, verify the actual CLI, API, service, build or test path. For approved captures, the publishing host needs `gh pr create --attach` or `gh pr edit --attach` for the selected operation and `curl` for readback. [Attach media to the PR description](skills/auto-maintain-mode/references/publication.md#attachments) only. Keep captures outside all Git repositories.

## Run

In Codex, use `$auto-maintain-mode <duration> [repo-url]`. Run inside the target checkout to use its `origin`, or supply a GitHub URL from any directory.

```text
$auto-maintain-mode 5hours
$auto-maintain-mode 1h https://github.com/OWNER/REPO
```

The [explicit URL takes precedence](skills/auto-maintain-mode/SKILL.md#target-repository). The duration is an upper bound. The leader stops early when there is no worthwhile work and reports PRs in merge order.

The leader saves cycle notes and the final reflection in the [private local journal](skills/auto-maintain-mode/references/run-tools.md#cycle-notes) at `$run/run.json`. Keep the run directory outside the checkout for recovery and future reviews. Store [temporary helpers](skills/auto-maintain-mode/references/run-tools.md#temporary-helpers) under `$run/tmp/helpers/`. Use `leader.py observe "$run"` for live worker updates and [metrics](skills/auto-maintain-mode/references/run-tools.md#metrics) for elapsed time and token estimates.

### During a run

Send either [chat command](skills/auto-maintain-mode/SKILL.md#in-run-chat-commands) in the same Codex conversation. The leader replies and immediately continues the current work.

| Message | Effect |
| --- | --- |
| `progress` | Summarize time remaining, current work, verified results, PRs, blockers and what comes next. |
| `steer <prompt>` | Prioritize the requested task in the next eligible cycle. For example, `steer Fix stale results after canceling a search.` |

The leader reconciles requests with the user's latest intent, dependencies and mandatory stack repairs. The original deadline and verification requirements stay in effect.

## How work is selected

[Discovery](skills/auto-maintain-mode/references/discovery.md) starts with questions about real workflows. A lifecycle review can uncover invalid transitions, and a benchmark can show that a proposed optimization is unnecessary. Both count as investigations. The leader balances discovery, implementation and verification against the remaining time. The suggested exploration budget and wrap-up reserve guide planning.

Use [leader.py plan](skills/auto-maintain-mode/references/run-tools.md#opportunities-and-coverage) to inspect the current queue, discovery time remaining, blocking reviews, unpublished improvements and coverage by mode and area. The leader chooses what to pursue and which specialist fits each task. A testing specialist can verify a bugfix.

The writer chooses focused checks. The leader [allocates verification work](skills/auto-maintain-mode/references/worker-protocol.md#choose-verification-work) according to risk and project requirements. Independent verifiers can [reuse a verified build](skills/auto-maintain-mode/references/candidate-tree.md#reuse-a-build) with separate test state. A blocking finding prompts the leader to decide which remaining checks still help.

## Operation and recovery

For timing-dependent issues, [confirm the cause](skills/auto-maintain-mode/references/execution.md#timing-diagnosis) using evidence that explains the failure. The leader decides whether a CI result warrants waiting, investigating or continuing independent work. Report failures and incomplete checks at wrap-up.

The [run tools](skills/auto-maintain-mode/references/run-tools.md) validate journal entries and check the PR stack. Before selecting another change, inspect reviews and prioritize regressions introduced by earlier PRs. The leader reports which changes depend on later repairs and whether the stack was tested with current upstream changes.

On the VM, isolate each task's disposable work from its evidence. Use the [candidate script](skills/auto-maintain-mode/references/candidate-tree.md) for every change. Replay relevant earlier scenarios and check the destination's identity, content and resolved references for data transfers. Confirm private test servers have stopped before reclaiming work.

## Test the protocols

Run `python3 -B -m unittest discover -s tests` from the repository root. The offline tests exercise isolation, replay drift, recovery, stack inspection and local cycle notes using temporary Git repositories and local bare remotes. Test doubles stand in for GitHub, attachment downloads, SSH and Herdr. No account, active VM or external publication is required.
