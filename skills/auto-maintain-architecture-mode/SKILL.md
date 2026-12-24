---
name: auto-maintain-architecture-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify module boundaries, ownership, and dependency direction.
---

# Give state and policy a clear owner

## Investigate

- Trace a real change with excessive impact. Find cycles, mixed responsibilities, duplicated business rules, multiple owners, inverted dependencies, leaked internals, and parameter chains.
- Use `$principle-foundational-thinking` to trace data and mutations. For competing writers, consult `$principle-separate-before-serializing-shared-state`.
- Compare viable alternatives when the ownership decision is unclear. Use the local design steps in `$architect` if helpful. Weigh migration cost and caller burden. Return contested decisions to the leader.

## Implement

- Pin consumer behavior with the contract checks in `refactoring.md`. Keep domain rules with their owner. Use `$principle-boundary-discipline` for validation at external boundaries.
- Confirm all impacted callers fit the scope. For API changes, apply `$principle-migrate-callers-then-delete-legacy-apis` without leaving parallel paths.

## Verify

- Exercise a real consumer and indirect callers. Confirm the conflicting writer, cycle, or unwanted dependency disappeared. Check normal and failure paths.
- Apply `$principle-minimize-reader-load` to the same change scenario. Verify which modules and private details a caller must now understand.

## Evidence

Use the assigned `verification.py scan` rules to list literal edges and `compare` to show additions and removals. Trace indirect callers yourself before concluding that ownership changed.

Explain the ownership change, dependency direction, migration cost and effects on consumers. Use a diagram when it clarifies the change. Distinguish proposed edges from observed dependencies.

## Skip when

Skip speculative layers and architecture preferences. If local deletion suffices, return a simplification candidate. Defer changes that cannot update all callers safely.
