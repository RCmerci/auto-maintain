# Simplify a state machine

## Investigate

Use `$principle-model-the-domain` to find the state owner, derived values, unreachable transitions and potentially equivalent phases. Record a parent replay that could distinguish the phases, such as retrying after cancellation both before and after a late completion. Capture available actions, outputs, errors and ordered effects at each step.

For complex event orderings, use `$statechart` with TLA+ when useful. It may install its required dependencies on the assigned VM. Check underlying transitions because a shared chart label can hide different behavior.

## Implement

Derive redundant flags from the authoritative state. Preserve behavior by default. Allow a minor difference only when the brief explains why it makes sense for the user's goal and expected outcome. If in doubt, require equivalence.

Preserve ownership, data integrity, safety and progress. Report unrelated defects separately.

## Verify

Replay the parent sequence on the frozen candidate. After each event, compare available actions, outputs, errors and the order and count of effects. Check that the operation can still finish. Verify any intended difference from the user's perspective and require equivalence everywhere else. Flag missing baselines and unexplained differences. State the limits of the replay or model.
