# Maintenance operations

The operations below belong to the shared maintenance process. The leader supplies decisions, identity and authorization. Specialists design checks and interpret evidence. Tools accept explicit inputs and return facts or unmet constraints. Keep product commands, fixtures, device management and UI scenarios in the assignment. The inventory does not authorize an action.

Use the [leader guide](../skills/auto-maintain-mode/references/run-tools.md) for event formats. Commands refer to the [bundled scripts](../skills/auto-maintain-mode/scripts). Event names below are inputs to `leader.py run-manifest record` or observations recorded by the corresponding command.

## A. Run setup and identity

The agent selects the target, hosts, time budget, required capabilities and authority. See [preflight](../skills/auto-maintain-mode/references/execution.md#preflight).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| A01 | `operations.py clock` | Run start and deadline |
| A02 | `operations.py target` | Canonical host, name, repository ID, branch and full SHA |
| A03 | `operations.py inspect` | Single matching fetch and push destination for origin |
| A04 | `operations.py probe` | Tools, versions, paths and available bytes |
| A05 | `operations.py probe` | Read access, reported permissions, signing, identity and attachment flags |
| A06 | `authorization`, `permit` | Active scope, actor, destination and operation |
| A07 | `run-manifest init` | Private, single-use run identity |
| A08 | `operations.py lock` | Exclusive checkout ownership by run, inode and device |
| A09 | `operations.py inspect`, `lock` | Branch, head, index and worktree baseline |
| A10 | `prepare-worker-skills.sh` | Specialist revision, tracked contents and unexpected files |
| A11 | `run-manifest init`, `probe`, `remote-check` | Leader, VM and executable fingerprints |
| A12 | `operations.py deploy` | Private transfer, destination, modes and digest readback |
| A13 | `operations.py leader-identity` | Login, account ID and email for Git author and committer |

## B. Journal, timing and cycle records

The leader interprets user requests and decides which items to pursue, combine or defer. See [the journal](../skills/auto-maintain-mode/references/run-tools.md#leader-journal).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| B01 | `run-manifest record` | Locked atomic append with stable event keys |
| B02 | `leader.py progress` | Event times, elapsed intervals and open endpoints |
| B03 | `leader.py plan` | Overlapping discovery intervals counted once |
| B04 | `worker start`, `progress` | Run deadline validation and overdue tasks |
| B05 | `steer`, `phase` | Explicit selection or deferral of a pending request |
| B06 | `leader.py plan` | Eligible work, time remaining and stale revisions |
| B07 | `opportunity` | Historical coverage, current dispositions and consolidated gaps |
| B08 | `leader.py progress` | Local snapshot, observation time and outstanding work |
| B09 | `note`, `run-manifest show` | Local cycle notes and operational summary with stable event keys |
| B10 | `metrics` | Worker time, overlapping intervals, transcript usage estimates and optional leader usage |
| B11 | `record-result`, `record-receipt`, `record-pr` | Journal bindings for explicit decisions and reviewed readbacks |
| B12 | `run-manifest init`, `progress`, `finish` | Private per-run temporary helper directory and inventory |
| B13 | `opportunity`, `candidate_rejected`, `plan` | Change scope and advisory signals for recurring problems |

## C. Worker lifecycle and resources

The leader chooses roles, write scope, tasks, machines, consumers and leases. See [worker execution](../skills/auto-maintain-mode/references/execution.md#worker-lifecycle).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| C01 | `worker start` | Serialized capacity check and `hc run` launch, up to four live terminals per VM |
| C02 | `vm.py scratch-manager create` | Owned work and separate retained evidence |
| C03 | `worker start` | VM, workspace, `hc` terminal address, agent name and task binding |
| C04 | `worker brief` | Role, specialist, hard stop, write and capture permissions |
| C05 | `worker start` | Exclusive resource and overlapping write checks |
| C06 | `worker status` | Bound session status and private transcript |
| C07 | `close-task` | Idle check, verified exit and removal of the finished terminal |
| C08 | `record-release`, `reconcile` | Exit, release receipt and outstanding cleanup |
| C09 | `scratch-manager clone` | Private no-checkout clone at the expected parent |
| C10 | `scratch-manager seed` | Independent copy of verified input bytes and modes |
| C11 | `vm.py cache-key` | Source, lock, toolchain, platform and configuration key |
| C12 | `vm.py run-isolated` | Private CLI state and confirmed empty server inventory |
| C13 | `observe` | Live worker status, transcript changes and optional VM resource facts |
| C14 | `worker start`, `vm.py worker-command` | Pi guard handshake, scoped writes and approved recipe hashes |

## D. Git checkpoints and frozen candidates

The agent reviews the entire change, declares expected paths and decides whether prose qualifies. See [the candidate protocol](../skills/auto-maintain-mode/references/candidate-tree.md).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| D01 | `operations.py begin` | Branch derived from run and cycle at confirmed parent |
| D02 | `operations.py checkpoint` | Head, index, binary changes and selected untracked files |
| D03 | `operations.py audit` | Exact changed paths and modes, including rename endpoints |
| D04 | `verify-candidate.sh freeze` | Private index, candidate tree, patch and pack |
| D05 | `operations.py audit` | Nonempty reviewed binary diff digest |
| D06 | `verify-candidate.sh materialize` | Expected tree in a fresh independent clone |
| D07 | `verify-candidate.sh check` | Actual head, index, worktree and untracked inventory |
| D08 | `run-manifest record --prose-repo` | Git object metadata and declared regular prose paths |
| D09 | `publish.py` commit | Frozen index and tree checked again before staging |
| D10 | `verify-candidate.sh confirm` | Sole parent, committed tree and clean checkout |
| D11 | `verification.py build-inputs`, `result` | Build fingerprints, changed inputs and fresh checks on each freeze |

## E. Fixed validation and evidence collection

The verifier defines the contract, schedule, representative inputs and interpretation. See [fixed observations](../skills/auto-maintain-mode/references/verification.md).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| E01 | `checklist`, `freeze` | Version, assigned cases, fixtures, platforms and artifact names |
| E02 | `verification.py run` | Reviewed executable, literal arguments and input hashes |
| E03 | `verification.py run` | Attempt output, elapsed time, timeout, exit and counts |
| E04 | `vm.py replay-regressions` | Approved recipes, isolated logs and tree integrity |
| E05 | `verification.py compare` | Presence and exact match of declared control fields |
| E06 | `verification.py control` | Clean baseline, approved mutation and expected failing IDs |
| E07 | `verification.py trace` | Marker order and hit counts within individual attempts |
| E08 | `verification.py benchmark`, `samples` | Fixed order, warmup, raw data, quantiles, deltas and plot |
| E09 | `verification.py compare` | Ordered data, duplicate counts, IDs and metadata |
| E10 | `verification.py files` | Artifact identity, size, digest and copy comparison |
| E11 | `verification` | Explicit impact, interface evidence, platform, fixture and verdict fields |
| E12 | `verification.py scan` | Local links, heading text, snippets and exact help flags |
| E13 | `compare`, `files` | Locked and observed package maps, changed entries and file hashes |
| E14 | `scan`, `compare` | Tracked references and changes to supplied dependency edges |
| E15 | `run` | Pinned checker, model and configuration, specified result fields and raw trace |
| E16 | `media.py` | Decode, packet timing, contact sheets and attachment bytes |

## F. Verification and publication gates

The agent makes the acceptance decision, links repairs and resolves contradictory evidence. See [independent verification](../skills/auto-maintain-mode/references/run-tools.md#independent-verification).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| F01 | `task`, `verification` | Every writer separated from every verifier |
| F02 | `freeze`, `result` | Independently recorded parent, tree, build and case |
| F03 | `checklist`, `result`, `resolution` | Complete assignments and no unresolved negatives |
| F04 | `opportunity`, `evidence` | Current proof version, reopening and invalidation |
| F05 | `worker start`, `verification`, `permit`, `pr` | Holds and permitted repair links at each step |
| F06 | `leader.py plan` | Direct and inherited holds on the recorded stack |
| F07 | `triage`, `resolution` | Subsequent published repair or current disproof linkage |
| F08 | `leader.py progress` | Verified but incomplete transitions and reconciliation reads |

## G. Authorized publication and media

The agent approves each action, destination, text and capture. See [publication](../skills/auto-maintain-mode/references/publication.md). Every write uses a separate permit and readback.

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| G01 | `commit` | Normal hooks, one commit and actual metadata |
| G02 | `fetch` | Original VM object, parent, tree and reviewed diff |
| G03 | `push`, `create` | Destination, base, remote head and matching PR inventory |
| G04 | `push` | Leader HTTPS push with the active `gh` login, exact SHA without force and remote tree readback |
| G05 | `create` | Ready PR, base, head, title, body, actor and identity |
| G06 | `audit`, `permit` | Reviewed paths, excluded capture bytes and media digests |
| G07 | `create`, `edit` | Native description attachments and returned URLs |
| G08 | `check-stack` | Case headings, exact links and signed image and video identities |
| G09 | `leader.py apply-publication` | HTTPS reviewer download, allowed hosts and matching bytes |
| G10 | `media_update` | Same PR and head, latest comparison predecessor |
| G11 | `edit` | One approved description, prior body digest and preserved links |
| G12 | `create`, `edit` | Paginated file count, paths, sole parent and tree |
| G13 | `inspect-publication` | Read-only comparison against the original create or edit permit |
| G14 | `repair`, `push`, `record-pr` | Reviewed stack tip, no open dependent PR, fast-forward and readback |

## H. Stack checks, recovery and closeout

The agent reviews applicability, upstream equivalence, open risks, the stop reason and the final report. See [closeout](../skills/auto-maintain-mode/references/run-tools.md#recovery-and-closeout).

| ID | Command or event | Fact or constraint |
| --- | --- | --- |
| H01 | `check-stack` | State, draft, parents, refs, trees, conflicts and target movement |
| H02 | `check-stack` | Named checks and missing or pending observations at the actual head |
| H03 | `check-stack` | Paginated issue, review and inline comment versions |
| H04 | `operations.py upstream` | Path intersections, tree IDs and non-publishing merge outcome |
| H05 | `resume`, `upstream` | Active authorization, merged tip, current target and dependencies |
| H06 | `leader.py reconcile` | Identity, last event, lock, workers, refs and uncertain operations |
| H07 | `run-isolated`, `close-task --services-empty` | Empty server list, task and consumer exit records |
| H08 | `scratch-manager release` | Owned disposable directory removed and evidence retained |
| H09 | `cache-preview`, `cache-release` | Rechecked disposable inventory, identities and bytes |
| H10 | `operations.py unlock` | Confirmed release, clean checkout, matching lock and absence |
| H11 | `leader.py finish` | Timing, counts, stack order, holds, evidence and omissions |
