---
name: auto-maintain-bugfix-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify repairs to reproducible product defects.
---

# Restore a promised behavior

## User-perceptible fixes

Treat a bug as user-perceptible if a person using the product can observe its effect, even when the cause is in storage, sync or other internal code. Examples include missing content after reopening, an incorrect date, a crash, a stalled action or unexpected navigation. State the user action and symptom. If there is no observable user effect, explain why and provide the relevant contract evidence.

For a user-perceptible app fix, provide a matched Before and After pair for the PR body. Use screenshots for stable results or real-time recordings for timing, gestures, crashes or transitions. Record the trigger through the outcome. For a non-GUI fix, compare the same input and its observed results on both revisions.

## Investigate

- Inspect existing failing tests, recent regressions, boundary inputs, and error paths in scope. Establish expected behavior from the contract or a known good revision.
- For serialization, encoding, protocol or storage boundaries, prefer a differential replay against an independent reference implementation. Record its version and settings. Feed both readers the same bytes or both writers the same logical input. Compare the complete contract-defined result, including order and values where significant. A successful return can hide corruption.
- Use the diagnosis steps of `bug-fix.md` and `$principle-fix-root-causes`. Minimize the trigger, capture the failure on the parent revision, and find the first incorrect decision.
- Record **Before** on the confirmed parent using the affected interface. For an app, use authorized test data. If login is needed, check `secrets` for a dedicated test account. Finish sign-in outside the capture. Use a safe dataset for shared media.
- Use a nearby passing case when it helps distinguish the cause. Use `$blast-radius` to test whether other paths share the cause. When the evidence suggests another protocol assumption, vary one factor at a time, such as string width at fixed item count or item count with ASCII alone. Return independent defects to the leader for separate cycles.

## Implement

- Preserve the original reproduction, expected result and Before evidence. If a required baseline is missing, return to the leader before editing. Use `$tdd` for an explicit regression test or a cheap local test. When adding a regression test, confirm its assertion fails on the parent for the target reason.
- Fix the proven cause within scope. Keep the original reproduction runnable when a new test would require disproportionate setup.
- Use `$principle-attack-the-premise` if repeated attempts depend on the same failed assumption.

## Verify

- Independently run the affected workflow on the frozen candidate under comparable conditions. Match the platform, viewport and medium for app captures. Repeat the affected side if its revision changes.
- Replay the minimal input and relevant controls or shared paths on the frozen candidate. Compare the full result with the expected behavior established on the parent.
- Check what each command's exit status means. A script that succeeds when it reproduces the bug cannot certify a fix. Require positive evidence of the expected behavior. Report remaining failures or inconclusive runs without editing.

## Evidence

Use the assigned `verification.py compare` fields on matched inputs and `files` to index the captures. Explain how the observations distinguish this defect.

Return your assigned evidence and a short caption naming the action and observed result. Include revision IDs, steps, commands, exit criteria and limitations. For headless behavior, add the exact input, expected result and its source, actual response or stored state, and the assertion used.

Give the leader private paths and digests only. Keep media out of Git. The leader reviews privacy, approves the files for PR description attachments and inspects the rendered result. Report missing, unsafe or mismatched evidence before publication.

## Skip when

Do not patch an unconfirmed cause. If the failure cannot be reproduced, return the attempted inputs, observations, and missing conditions. Escalate unclear product intent.
