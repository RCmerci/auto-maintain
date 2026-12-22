---
name: auto-maintain-bugfix-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify repairs to reproducible product defects. Require paired Before and After app screenshots or recordings in the PR for user-perceptible fixes.
---

# Restore a promised behavior

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## User-perceptible fixes

Treat a bug as user-perceptible if a person using the product can observe its effect, even when the cause is in storage, sync or other internal code. Examples include missing content after reopening, an incorrect date, a crash, a stalled action or unexpected navigation. State the user action and symptom. If there is no observable user effect, explain why and provide the relevant contract evidence.

For every user-perceptible fix, the **PR body must include a Before / After comparison from the running app**. Use two matched screenshots for a stable result or two real-time screen recordings for timing, gestures, crashes or transitions. Each recording starts before the trigger and runs through the outcome. Logs, mockups, test output, text descriptions and a single final capture cannot replace the pair.

## Investigate

- Inspect existing failing tests, recent regressions, boundary inputs, and error paths in scope. Establish expected behavior from the contract or a known good revision.
- For serialization, encoding, protocol or storage boundaries, prefer a differential replay against an independent reference implementation. Record its version and settings. Feed both readers the same bytes or both writers the same logical input. Compare the complete contract-defined result, including order and values where significant. A successful return can hide corruption.
- Use the diagnosis steps of `bug-fix.md` and `$principle-fix-root-causes`. Minimize the trigger, capture the failure on the parent revision, and find the first incorrect decision.
- Capture **Before** on the confirmed parent SHA before editing. Use the affected web app, desktop app or simulator. Prefer existing authorized test data. If login is needed, check `secrets` for a dedicated test account. Finish sign-in outside the capture. Use a safe reproduction dataset for shared media. Return the platform, build, starting state, actions and artifact path privately to the leader.
- Check a nearby passing case. Use `$blast-radius` to test whether other paths share the cause. When the evidence suggests another protocol assumption, vary one factor at a time, such as string width at fixed item count or item count with ASCII alone. Return independent defects to the leader for separate cycles.

## Implement

- Preserve the original reproduction, expected result and Before media. If a required baseline is missing, return to the leader before editing. Use `$tdd` for an explicit regression test or a cheap local test. Confirm the correctness assertion fails on the parent for the target reason.
- Fix the proven cause within scope. Keep the original reproduction runnable when a new test would require disproportionate setup.
- Use `$principle-attack-the-premise` if repeated attempts depend on the same failed assumption.

## Verify

- Independently run the affected user workflow on the frozen candidate. Capture **After** with the same platform, viewport, data, initial state, actions and medium as Before. Verify the positive outcome and inspect both captures. Repeat the affected side if its revision changes.
- Replay the minimal input, passing control and relevant shared paths on the frozen candidate. Compare the full result with the expected behavior established on the parent.
- Check what each command's exit status means. A script that succeeds when it reproduces the bug cannot certify a fix. Require positive evidence of the expected behavior. Report remaining failures or inconclusive runs without editing.

## Evidence

Return your assigned evidence and a short caption naming the action and observed result. Include revision IDs, steps, commands, exit criteria and limitations. For headless behavior, add the exact input, expected result and its source, actual response or stored state, and the assertion used.

The leader checks both captures for privacy and relevance. Only the authorized publisher uploads approved media. Embed the screenshots or link both playable recordings under **Before** and **After** in the PR body with captions. Check reviewer access and inspect the published comparison. If either side is missing, unsafe, inaccessible or mismatched, report the gap and hold publication and stack advancement. For local-only work, retain both captures privately without uploading.

## Skip when

Do not patch an unconfirmed cause. If the failure cannot be reproduced, return the attempted inputs, observations, and missing conditions. Escalate unclear product intent.
