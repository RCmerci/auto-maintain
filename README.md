# auto-maintain

[Auto Maintain Mode](skills/auto-maintain-mode/SKILL.md) coordinates time-boxed repository maintenance from a Codex chat. Read-only discovery compares several maintenance modes across the repository. Each implementation cycle with verified changes opens one ready-for-review GitHub PR. The next PR targets the preceding PR's branch. The leader never merges the stack.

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
- For every code change, [exercise the affected operation in the running web app, desktop app or simulator](skills/auto-maintain-mode/references/product-evidence.md#exercise-the-running-app). Tests, applicable TLA+/TLC checks and review complement this mandatory check. For approved captures, the publishing host needs `gh pr create --attach` or `gh pr edit --attach` for the selected operation and `curl` for readback. [Attach media to the PR description](skills/auto-maintain-mode/references/publication.md#attachments) only. Keep captures outside all Git repositories.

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

Requests are handled in arrival order. Mandatory stack repairs still come first. The original deadline and verification requirements stay in effect.

## How work is selected

[Discovery](skills/auto-maintain-mode/references/discovery.md) starts with questions about real workflows. A lifecycle review can uncover invalid transitions, and a benchmark can show that a proposed optimization is unnecessary. Both count as investigations. The leader budgets roughly one fifth of the run for exploration, revisits neglected areas between changes and gives serious regressions and confirmed high-impact failures priority.

Use [leader.py plan](skills/auto-maintain-mode/references/run-tools.md#opportunities-and-coverage) to inspect the current queue, discovery time remaining, blocking reviews, unpublished improvements and coverage by mode and area. Comparable candidates favor less recently improved modes and areas. Each worker has one role in one mode. Only the leader chooses which candidate proceeds to implementation.

## Operation and recovery

For timing-dependent issues, [confirm the cause](skills/auto-maintain-mode/references/execution.md#timing-diagnosis) with a failing trace and a passing control before editing. GitHub CI runs alongside local work and publication. At wrap-up the leader reports the stack's CI results, including any checks still waiting for runners, and finishes without waiting.

The [run tools](skills/auto-maintain-mode/references/run-tools.md) validate journal entries and check the PR stack. Before selecting another change, inspect reviews and prioritize regressions introduced by earlier PRs. The leader reports which changes depend on later repairs and whether the stack was tested with current upstream changes.

On the VM, isolate each task's disposable work from its evidence. Use the [candidate script](skills/auto-maintain-mode/references/candidate-tree.md) for every change. Replay relevant earlier scenarios and check the destination's identity, content and resolved references for data transfers. Confirm private test servers have stopped before reclaiming work.

## Test the protocols

Run `python3 -B -m unittest discover -s tests` from the repository root. The offline tests exercise isolation, replay drift, recovery, stack inspection and local cycle notes using temporary Git repositories and local bare remotes. Test doubles stand in for GitHub, attachment downloads, SSH and Herdr. No account, active VM or external publication is required.
