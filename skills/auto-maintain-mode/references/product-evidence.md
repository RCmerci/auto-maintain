# Product evidence across modes

## Exercise the running app

Trace the change to the operation that consumes it. Choose evidence that would expose a wrong result. A fresh verifier exercises that operation on the frozen candidate and compares it with the parent. Include relevant tests, model checks and code review. Pure prose changes need the relevant documentation checks.

For a command, API, service, library, build or test tool, run the real entry point. Record the invocation, inputs, expected and observed effects, build identity and retained evidence. Explain the choice in the [operation checks](run-tools.md#independent-verification). For example, verify a test discovery fix by running the test tool and comparing the collected cases. If the same change affects an app workflow, also exercise that workflow in the app.

For affected app behavior, use the running app. A model trace, CLI replay, API response, component harness or passing CI alone cannot establish app behavior.

1. **Before editing**, map each changed behavior to a user entry point. Pick the affected web browser, desktop app or mobile simulator. Exercise each distinct platform path the change affects. For shared logic, explain which representative client covers it and name untested clients. Confirm the build, access, disposable data and time needed for both runs.
2. **On the parent**, use representative, populated data that exercises the trigger and a nearby normal case. Reproduce the failure for a fix. For a behavior-preserving change, record the behavior to preserve. If a new operation is unavailable, show the prior user path and define the new expected result.
3. **On the frozen candidate**, a fresh verifier launches the [matching app build](candidate-tree.md#reuse-a-build). Confirm the running build identity and reset the fixture. Perform the same actions manually or through UI automation using real controls. Check the visible result and affected state. For durable writes, reopen or reload and verify persistence. For startup, open populated data and wait for the expected content. An installed binary, process, shell screen or absence of a crash is insufficient.
4. **Inspect and record** the parent and candidate identities, platform and version, build, fixture, actions, expected and actual results, captures and gaps. Keep screenshots or clips in private evidence. Add logs or persisted state for effects that are hard to see. Label test hosts and their limits. A host must run the real affected path. Reject mocks, stale builds and routes that bypass the changed code.
5. **Decide from observation.** A wrong result fails even if every other check passes. A missing app, unavailable simulator, unsafe fixture or incomplete run is inconclusive. Record the precise blocker or defer if time runs out. Never record passing verification, mark improved or publish until all affected operations pass. Rebuild and repeat after any change to the candidate.

For example, to verify a timeline timestamp fix, open a populated journal containing a block created between whole seconds. Check that the expected entry appears under the correct day, terminate the app, then reopen the same journal and check again. An empty journal would miss this regression.

## Choose data and access

- Recreate how people actually use the app, including realistic data volume, history, permissions, sync state and reopening existing work. Prefer authorized existing data in a dedicated test account or an isolated, sanitized copy of real data. Confirm the intended account, environment and dataset by identity before use.
- When login is required, the leader uses the `swarm_heart.list_secrets` MCP tool for the test host to find a dedicated test account by name and description. If the host ID is unknown, look it up with `swarm_heart.list_hosts`. A missing `secrets` CLI does not establish that no account is available. If the lookup fails, report that account availability is unknown.
- Use the approved secret provider on the test host and the normal app login and unlock screens. Limit access to the required entries. Never print, persist or relay values in arguments, worker briefs, transcripts, screenshots, logs or PRs. Avoid recording during authentication. If login is necessary and no suitable account is available, report the missing access.
- Use read-only actions on shared data. For writes, destructive scenarios and fault injection, prepare an authorized disposable copy or isolated test workspace. A test login grants no additional permission to change shared data or send messages. Do not use personal credentials or transfer private data between hosts.
- Use synthetic inputs for missing boundary cases, reproducibility or isolation when real data is unavailable, unsafe or insufficient. Preserve real-world structure and scale. Explain the choice and what it leaves untested. An offline fixture cannot prove authenticated behavior. Run both when a precise reproducer and a realistic workflow cover different risks.
- Record the data source category and non-sensitive setup steps. Keep evidence private. If a screen contains private data, retain a sanitized observation or redacted capture. Use safe representative data for shareable reproductions.

## Define the product invariants

For imports, exports, serialization and data transfers, classify fields before editing. Establish the expected behavior from the consumer contract, an independent reader or direct source queries. Record why a field belongs to each class.

| Class | Observable check |
| --- | --- |
| Transferred content | Compare the source to the first artifact and the destination. Include nonempty values and nested data. Two identical exports can share the same loss. |
| Destination-owned state | Start with distinct source and destination identities. Check both after the operation, including existing destination data. |
| References | Query the resolved destination entity. Include a missing target and a matching name with a different identity when relevant. Check that rejected operations leave no partial writes. |
| Regenerable representation | Specify which fields can change and which semantic constraints remain. Require exact bytes or ordering wherever the contract promises them. |

The verifier challenges assumptions shared by the implementation and the replay. Check that a plausible wrong result fails for the intended reason. If a previous assertion conflicts with a newly established product contract, retain the original failure and compare both sides independently. Document every allowed difference before accepting a revised replay. Never discard a failing case just to restore a green result.

## Capture on the VM

Workers use the pinned [before-after skill](../../before-after/SKILL.md) on the VM for capture and presentation. Follow that skill for alignment, side-by-side layout, titles and styling. For text or data, keep the original observations and share a sanitized comparison.

1. Put the user action, fixture, expected outcome, capture format, and delivery route in each relevant brief. Capture only the product after login. For full-display recording on a dedicated VM, follow the [Spacesd guide](../../before-after/references/spacesd.md) and ensure only the app is visible.
2. Assign a persistent private directory outside the checkout, keyed by run ID and cycle number. Give each role a separate output folder. Keep the files until delivery is confirmed.
3. Have the investigator or read-only baseline worker capture `before` on the confirmed parent SHA. A fresh verifier captures `after` on the [frozen candidate](candidate-tree.md). Match initial state, data, viewport, environment, and input. For different VMs, share approved copies and confirm comparable environments.
4. Record both identifiers, the scenario, replay steps, and file locations. Inspect the actual captures. Recapture a changed side if its revision changes. Never reconstruct a missing failure with a mockup.
5. The verifier [renders one bundle per case](../../before-after/SKILL.md#auto-maintain-verifier) and returns the receipt digest and private paths. The leader checks every finished comparison against its original captures. Missing or misleading output blocks acceptance. Return corrections to the verifier. If either side changes, regenerate the comparison.

| Change | Evidence for the reviewer |
| --- | --- |
| Every code change | Actual operations, matched observations, expected result and supporting evidence. Include an inline summary in the PR. |
| User-perceptible change affecting an app | Require a finished `before-after` comparison. Use PNG for a stable symptom, animated WebP for discrete checkpoints or real-time MP4 spanning the same trigger and outcome for transient behavior. This includes internal defects users notice on reopen, sync or interaction. |
| CLI, API, or headless defect | Compare terminal output, actual responses or persisted state with the same input. |
| Performance | Report comparable measurements, units, sample counts, variation, absolute results and relative change when defined. Use a chart if it clarifies the comparison. |
| Perceptible app latency | Require a real-time MP4 comparison from input to usable result. Keep recording separate from benchmark samples. |

## Hand off a bug replay

Include the following in the pi briefs. The investigator supplies the baseline, the implementer preserves it, and the verifier runs the same case against the frozen candidate.

| What to pass | What the verifier needs |
| --- | --- |
| Input | The fixture or deterministic generator, settings and seed. Identify which cases came from the reference implementation and which were constructed by hand. |
| Expected result | The contract or independent reference and how to obtain the expected values. Keep the expectation fixed across revisions. |
| Observed result | Each revision's actual output or state, stored separately with the build identity and command that produced it. |
| Verdict | The correctness assertion and the meaning of each exit status. Apply the same criterion to both revisions. It must fail on the parent for the diagnosed reason and pass on the candidate. |

If a detector exits zero when it finds the bug, label it as reproduction evidence. Check the expected output separately. Failed setup or a missing or incomplete capture makes the replay inconclusive. For differential replays, check the complete result on identical inputs. Keep the full comparison in scratch and use a short excerpt in the PR.

## Deliver to GitHub

- The verifier reports the checks performed and any gaps. The leader [reviews](worker-protocol.md#evidence-ownership) the finished comparison against both originals and approves only evidence that supports the claim. Exclude secrets, private data, unrelated windows, and machine paths from shared material.
- For text comparisons, put the observed values directly under **Before / After** in the PR's verification section. A chart rendered from measured values can also be included inline. Keep source data in the cycle directory.
- The leader checks privacy and approves the exact output file and digest. Keep the originals private. Use the [leader](publication.md#attachments) for GitHub PR description attachments only. Never commit captures on any branch.
- For a user-perceptible app change, attach each reviewed `before-after` output under its [case heading](publication.md#attachments). Explain the action and both outcomes. Keep raw captures private.
- Use [publication readback](publication.md#attachments) to verify download access, file integrity, media type, and placement in GitHub's rendered HTML. Run [recording verification](#private-media-tools) for each uploaded video. Reuse the local visual review for unchanged files during edits, retries, and stack checks.
- Open the PR in Computer Use only if automated checks are inconclusive, you suspect a display or playback issue, or the user requests visual inspection.
- If a required check fails or remains inconclusive, preserve the evidence and pause stack advancement until resolved. [Record replacements](run-tools.md#replace-comparison-links) after verification. Keep the private paths, PR reference and replay steps in the cycle record.

## Private media tools

Use the bundled Python script on reviewed captures in a private directory. Video operations require FFmpeg and ffprobe. Use a fresh directory for review frames. Only the verifier trims or aligns clips through `before-after`.

```sh
python3 "$tools/media.py" inspect capture.mp4
python3 "$tools/media.py" frames capture.mp4 frames --interval 2
python3 "$tools/media.py" verify-upload comparison.mp4 "$url" --host "$host" --sha256 "$digest"
```

`inspect` reports the digest, stream, decoded frame count, duration and packet timestamp anomalies. If the container omits the duration, `inspect` and `verify-upload` report `null` for that field. Both still require decoded frames. Reordered presentation timestamps alone do not prove a bad capture. Review frames and the contact sheet against the original.

For published recordings, use `verify-upload` once per attachment. The standard GitHub attachment redirect is covered by [publication defaults](publication.md). Pass `--redirect-host "$approved_host"` once per additional authorized host. The command checks the downloaded bytes against the approved file and runs the same full decode as `inspect` on that file. Review the returned `video` timing and frame counts. Avoid a second raw FFmpeg decode. Probe and decode diagnostics include a line count, a short sample and a private log path. Inspect relevant lines locally and remove the log after review.
