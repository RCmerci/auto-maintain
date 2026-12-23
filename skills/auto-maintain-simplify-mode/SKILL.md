---
name: auto-maintain-simplify-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify local simplifications that preserve ownership and default to equivalent behavior.
---

# Remove a concept a maintainer must track

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Trace one operation. Look for dead code, pass-through wrappers, premature abstractions, repeated logic or validation, and unnecessary generics or interfaces.
- In stateful code, [look for redundant state and transitions](references/state-machines.md#investigate), including derived values stored twice.
- Check retired flags, configuration, fallbacks, compatibility code, obsolete APIs, comments, TODOs, and tests against current callers and requirements.
- Trace indirect registrations, generated references, and runtime loading. Use `$blast-radius` to test uncertain deletion assumptions.

## Implement

- Pin outputs, errors, and effects before editing using the equivalence method from `refactoring.md`. Apply `$principle-subtract-before-you-add` and `$principle-laziness-protocol` to remove the smallest complete redundancy.
- For state machines, [apply the user-facing equivalence criteria](references/state-machines.md#implement).
- For API changes, use `$principle-migrate-callers-then-delete-legacy-apis`. Update callers and remove obsolete paths together. Return cross-module ownership changes to the leader.

## Verify

- Replay representative normal and error cases on the frozen candidate against the parent baseline. Compare outputs and relevant side effects. Check indirect consumers and stale references.
- For state machines, [replay event sequences](references/state-machines.md#verify) across the changed transitions.
- Use `$principle-minimize-reader-load` to compare the branches, concepts, and mutable state required to explain the operation.

## Evidence

Use `verification.py compare` for declared outputs and effects and `scan` for known references. Review reachability, observable behavior and the remaining maintenance cost yourself.

Name what a future contributor no longer needs to understand. Return the before/after path, evidence of safe removal, and comparison results. Identify any intentional behavior change and its user-facing rationale.

## Skip when

Skip line-count targets, renaming preferences, and edits that only move complexity. Report uncertain reachability or out-of-scope callers before deleting anything.
