---
name: auto-maintain-bugfix-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify repairs to reproducible product defects.
---

# Restore a promised behavior

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Inspect existing failing tests, recent regressions, boundary inputs, and error paths in scope. Establish expected behavior from the contract or a known good revision.
- For serialization, encoding, protocol or storage boundaries, prefer a differential replay against an independent reference implementation. Record its version and settings. Feed both readers the same bytes or both writers the same logical input. Compare the complete contract-defined result, including order and values where significant. A successful return can hide corruption.
- Use the diagnosis steps of `bug-fix.md` and `$principle-fix-root-causes`. Minimize the trigger, capture the failure on the parent revision, and find the first incorrect decision.
- Check a nearby passing case. Use `$blast-radius` to test whether other paths share the cause. When the evidence suggests another protocol assumption, vary one factor at a time, such as string width at fixed item count or item count with ASCII alone. Return independent defects to the leader for separate cycles.

## Implement

- Preserve the original reproduction and expected result before editing. Use `$tdd` for an explicit regression test or a cheap local test. Confirm the correctness assertion fails on the parent for the target reason.
- Fix the proven cause within scope. Keep the original reproduction runnable when a new test would require disproportionate setup.
- Use `$principle-attack-the-premise` if repeated attempts depend on the same failed assumption.

## Verify

- Replay the minimal input, passing control and relevant shared paths on the frozen candidate. Compare the full result with the expected behavior established on the parent.
- Check what each command's exit status means. A script that succeeds when it reproduces the bug cannot certify a fix. Require positive evidence of the expected behavior. Report remaining failures or inconclusive runs without editing.

## Evidence

Provide your assigned side of the comparison. For visible behavior, capture the same trigger in screenshots or short real-time recordings. For headless behavior, return the exact input, expected result and its source, actual response or stored state, and the assertion used. Include commands, the meaning of exit codes, cause, artifact paths and a short caption.

## Skip when

Do not patch an unconfirmed cause. If the failure cannot be reproduced, return the attempted inputs, observations, and missing conditions. Escalate unclear product intent.
