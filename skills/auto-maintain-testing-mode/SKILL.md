---
name: auto-maintain-testing-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify behavioral test coverage, test reliability, and suite simplification.
---

# Make a test detect the right failure

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Map critical user behavior to assertions using `$principle-test-behavior-not-implementation`. Identify gaps, ineffective assertions, duplicate coverage, and implementation coupling.
- Before injecting a fault for a suspected coverage gap, trace the input from its producer through conversions and guards to the public behavior. Identify the exact value or event that reaches the decision. A public contract requiring that case also suffices, even without a current caller.
- If only a hand-built internal state reaches the branch, lower its priority and report the missing link. When a producer translates an error, test the form the consumer receives.
- Inspect fixture and mock complexity, setup cost, order dependence, and flakes. Record the seed, order, clock, or shared resource that triggers a failure.

## Implement

- Use only the test-writing and failure-confirmation steps of `$tdd` for a requested regression or cheap reproduction. Leave production behavior untouched.
- Assert public outcomes. Use `$principle-laziness-protocol` to trim setup, mocks, and duplicate or brittle checks only after preserving each distinct guarantee.
- Isolate shared state and wait on observable events. Never hide a failure with sleeps, retries, weaker assertions, or skipped tests.

## Verify

- Apply `$principle-prove-it-works`. Show the check fails for the intended regression and passes on correct behavior using a known bad fixture or a disposable broken copy.
- Run neighboring cases. For flakes, repeat the triggering order and a control order. For deletion, show the surviving check still catches the fault. Measure setup cost if claiming savings.

## Evidence

Use `verification.py control` to match the approved mutation digest and exact failing test IDs. Inspect each failure to establish that it exercises the intended contract.

Return the protected behavior, production trace or contract, failure and success observations, reproducible inputs, and surviving coverage. Report any real product defect separately with the original expectation intact.

## Skip when

Skip coverage quotas and duplicate tests with no distinct signal. If the failing behavior is a product defect, hand it back to the leader. Do not accept it as expected behavior.
