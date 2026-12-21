---
name: auto-maintain-bugfix-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify repairs to reproducible product defects.
---

# Restore a promised behavior

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Inspect existing failing tests, recent regressions, boundary inputs, and error paths in scope. Establish expected behavior from the contract or a known good revision.
- Use the diagnosis steps of `bug-fix.md` and `$principle-fix-root-causes`. Minimize the trigger, capture the failure on the parent revision, and find the first incorrect decision.
- Check a nearby passing case. Use `$blast-radius` to test whether other paths share the cause. Return independent defects to the leader.

## Implement

- Preserve the original reproduction before editing. Use `$tdd` for an explicit regression test or a cheap local test. Confirm it fails for the target reason.
- Fix the proven cause within scope. Keep the original reproduction runnable when a new test would require disproportionate setup.
- Use `$principle-attack-the-premise` if repeated attempts depend on the same failed assumption.

## Verify

- Replay the minimal input on the integrated result, then the nearby control and relevant shared paths. Compare with the captured failure.
- Confirm the regression check distinguishes the broken and corrected behavior. Report any remaining failure to the leader without editing.

## Evidence

Pair before/after screenshots or short real-time recordings of the same trigger. For headless behavior, compare actual responses, output, or persisted state. Return commands, cause, artifact paths, and a caption explaining the visible difference.

## Skip when

Do not patch an unconfirmed cause. If the failure cannot be reproduced, return the attempted inputs, observations, and missing conditions. Escalate unclear product intent.
