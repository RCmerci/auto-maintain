# Authorized publication

The leader interprets the user's instructions, reviews content and requests each operation separately. A journal entry, capability probe or permit file cannot establish user consent. Never transfer credentials. Use only private, authenticated transport between the two authorized hosts.

## Authority

Before requesting a write, record an `authorization` event with a stable key. Use the confirmed repository, run, destination, actor, location and exact action list. Name the authorization source in `evidence`. Use `supersedes` to replace or revoke a prior grant. An empty action list revokes the named grant. Recheck the current decision before handing over a request.

```json
{"kind":"authorization","cycle":"00","run_id":"demo","repo_id":123,"destination":"github.com/owner/repo","location":"vm","actor":"publisher","committer":"approved-login","actions":["commit"],"evidence":"User approval for this repository and run"}
```

Before the first commit, run `printf '%s\n' '{"host":"github.com"}' | "$tools/operations.py" leader-identity` on the leader with the target host. Use the returned login as both the VM grant's `committer` and the leader grant's `actor`. The VM actor identifies the publishing role. Record the approved private SSH source on the leader grant.

Each permit binds the login, numeric account ID and email. GitHub.com uses `ID+LOGIN@users.noreply.github.com`. Other hosts require a public profile email. The VM sets both Git identities for that command only. Ignore VM Git defaults. Inspect both names and addresses in the commit, fetched object and GitHub readback. Account association alone cannot guarantee a CLA pass.
 Run preflight without token environment overrides. Publication ignores `GH_TOKEN`, `GITHUB_TOKEN` and their Enterprise equivalents. Stop if the login is unavailable or differs from the approved actor.

```json
{"kind":"authorization","cycle":"00","run_id":"demo","repo_id":123,"destination":"github.com/owner/repo","location":"leader","actor":"approved-login","source":"ssh://user@machine/path/to/checkout","actions":["fetch","push","create","edit","attach"],"evidence":"User approval for this repository and run"}
```

Include only authorized actions. Record `resume` only when authorized. For `https://github.com/user-attachments/assets/<id>`, the verifier accepts a direct HTTPS redirect to `github-production-user-asset-6210df.s3.amazonaws.com` by default. Set `redirect_hosts` to the exact additional HTTPS hosts approved for reviewer downloads, if any. Use a private bare repository on the leader with an HTTPS `origin` for the confirmed GitHub repository. Push uses `gh auth git-credential` for this command only.

## One operation

1. Register the [independent proof](run-tools.md#independent-verification) including the audited diff and approved media. Confirm the live stack and exclusive publication access. Track pending cleanup for exited read-only tasks through closeout. Review the request and check that the authorization still applies.
2. On the leader, run `"$leader" permit "$run" 02 < request.json > permit.json`. The leader binds the request to the current parent, branch, proof, tools and deadline and saves an outstanding intent. Inspect the output. Keep the handoff private. For the first PR, the remote base SHA can advance beyond the verified commit parent. Check the target against the assessed SHA in the permit. For every dependent PR, require the exact parent head. If the target moves during a handoff, inspect the outcome and reassess the change before requesting a new permit.
3. For `commit` only, start a fresh guarded VM publisher **before** issuing the permit. Have it wait for the handoff. Transfer the complete permit privately into its task as `evidence/permit.json` using an atomic rename. The publisher calls `am-run commit` once. The VM dispatcher checks the assignment, invokes `publish.py --apply` and saves `evidence/receipt.json` exclusively. Reconcile any missing or incomplete receipt before continuing. For every other action, keep the permit on the leader and run `"$leader" apply-publication "$run" < permit.json > receipt.json` there. The fingerprint detects accidental changes. It is not a signature. An offline host cannot observe a later revocation. Discard any outstanding copy on a change of authority, evidence, scope or stack. The handoff expires after two minutes or at the run deadline, whichever comes first.
4. Review the result, return the exact receipt privately and record it on the leader with `"$leader" record-receipt "$run" < receipt.json`. Use the same key and data if acknowledgement is lost.

```json
{"action":"commit","authorization":"vm-grant","location":"vm","actor":"publisher","repo":"/vm/checkout","message":"Stop canceled results from reappearing"}
```

The executing host stores the receipt at `auto-maintain/publications/<fingerprint>/receipt.json` under its absolute `XDG_STATE_HOME`, falling back to `$HOME/.local/state` for unset, empty or relative values. Keep that root stable across retries. If it changes, reconcile the actual operation before retrying.

Each request requires `action`, `authorization`, `location`, `actor` and absolute `repo` on that host. Use the exact commit ID returned by the VM throughout.

| Action | Additional fields | Readback |
| --- | --- | --- |
| `commit` | Approved `message` | Hook-preserving commit, head, sole parent, verified tree, author, committer and subject |
| `fetch` | `head` and approved `source` | Original VM commit and binary diff in a private bare repository with the confirmed GitHub `origin` |
| `push` | `head` | Matching branch, GitHub commit, parent and tree. No force push. |
| `create` | `head`, `title`, reviewed `body` including any parent link and approved `media` | A single matching ready PR, actor, title, body, base, head, tree, file set and attachment URLs |
| `edit` | `head`, `number`, entire approved `body`, `previous` SHA-256 of the current raw body and any new `media` | Updated description for that PR. Preserve links to unchanged evidence. |

Confirm the [attachment checks](product-evidence.md#deliver-to-github) before accepting the PR. After approval, run `"$leader" record-pr "$run" 02` to bind the PR fields and comparison URLs to the confirmed receipts. Only this separate agent decision advances the stack. Record a subsequent media change as a [replacement](run-tools.md#replace-comparison-links).

## Append a review repair

When a blocking review affects the open stack tip, use the same PR if no open PR targets its branch. Check the live stack first. For a reviewed ancestor, an open dependent PR or comparison media on either change, use the normal stacked publication sequence. This preserves existing dependencies and the per-PR comparison checks.

1. Record the blocking triage with the reviewed PR number in `pr` and a repair `item`. Check the locked VM checkout at the published head on the original branch. Use `operations.py checkpoint` to preserve the clean checkout and stay on that branch. Give the repair a fresh cycle and independently verify the new tree on that head.
2. Before requesting a commit, record a `repair` event with the exact triage token and PR number. This binds the cycle to the current tip and its original branch and base.

```json
{"kind":"repair","cycle":"02","number":42,"token":"pulls/42/comments/123@2026-02-01T00:00:00Z-0123456789abcdef"}
```

3. Request and record `commit`, `fetch` and `push` as usual. Each permit checks for open dependents. The leader checks again before a normal fast-forward push. The push receipt confirms the original PR, the new sole-parent commit and the cumulative PR paths. Use `inspect-publication` with the push permit if the outcome is uncertain. Stop and reconcile on drift. Never retry on a changed parent.
4. Run `record-pr` for the repair cycle using the push receipt. Skip `create`. The journal keeps both proofs and shows one PR at its latest head. Record `addressed` with the new verification key and refresh `check-stack` to see checks for that head. Use the repair cycle for subsequent edits and the original branch as the base of the next PR.

## Attachments

Keep reviewed images and recordings outside every Git repository. Never create an evidence branch. Only the leader may attach the approved files to the PR description. Stage private copies on that host and verify their digests. Check [gh pr create](https://cli.github.com/manual/gh_pr_create) and [gh pr edit](https://cli.github.com/manual/gh_pr_edit) separately for `--attach` support. Missing capability stops that action.

On creation, supply one `media` entry per approved case. Each entry has the absolute `path` of the output in the case directory and the exact `sha256` from `receipt.output`. Use the case ID as the key. The executor stages each output as the case ID plus its lowercase suffix. Keep inputs and receipts private.

Use a separate heading for each case. Include its ID exactly after `Comparison:` when publishing multiple cases. For a single case, `### Comparison` is sufficient. Reference each staged filename once. For example, the following sections show a stable change and a recording.

```markdown
### Comparison: search
![Clearing stale results](./search.png)

### Comparison: cancel
![](./cancel.mp4)
```

For a sequence of checkpoints, use the case ID with the `.webp` suffix. On edits, keep every unchanged URL in the body and provide only the files being reattached. The approved output bytes must stay identical. The reader matches signed images and video players by GitHub asset ID without exposing signed URLs. For video slots, it accepts either the approved empty-alt Markdown wrapper or the bare attachment URL produced by `gh`.

For a later warning or counterexample, the leader chooses the exact affected PRs and composes each complete replacement body. Check the prior raw body digest and preserve the other sections. A new `counterexample` slot requires its own **Counterexample** label, file and approval. It may use a different medium from the comparison. Keep the original approved files at their recorded paths for the entire stack. For new and retained attachments, both publication readback and inspection verify the approved bytes, media signature, reviewer download path and rendered placement. Retained attachments are downloaded for comparison and never reuploaded. The leader reviews new media locally for privacy, relevance, and readability or playback before approval.

## Interruption

For an uncertain create or edit, run `"$leader" inspect-publication "$run" < permit.json` on the leader with the original permit and approved media available at their recorded paths. This read-only command checks the journal fingerprint, matching PR, actor, branches, commits, file set, body, rendered links and downloadable bytes. A nonzero result requires inspection. Compare the full PR if the returned diff is truncated. A badge marker is diagnostic only. Changes outside the approved attachment substitutions still fail the body check. Follow the [attachment checks](product-evidence.md#deliver-to-github) for any media. Unknown body changes may prevent attachment matching. The command never creates an operation, alters a PR or records a receipt.

Treat a failed response as an unknown outcome. A partial attachment upload can still change the PR. Keep the original handoff and inspect the checkout, exact refs, branch pair, PR body and uploaded files as applicable. A completed invocation returns its saved receipt on replay from the same account and host. A started invocation without a saved receipt cannot run again with that permit.

When remote inspection establishes the outcome, record the recovered receipt. If the step is unconfirmed, keep it pending. To close a disproved write, give a `receipt` event the same cycle, `intent`, `fingerprint` and specific readback `evidence`, omitting `action`. This does not assert completion. Inspect the cause before requesting any further action. Never repeat an uncertain upload, recreate a commit, change routes or expand access automatically.
