---
name: auto-maintain-testing-mode
description: Use for assigned work on behavioral coverage, flaky tests and suite simplification.
---

# Make a test detect the right failure

## Investigate

Connect a user-visible guarantee to its assertions. Before proposing a fault, trace what reaches the decision through conversions and guards. A producer may translate an error before the consumer sees it. Cite the contract if no current caller exercises a required case. Flag states reachable only in a contrived fixture.

For flakes, look for a triggering seed, order, clock or shared resource.

## Implement

Assert public outcomes. Preserve distinct guarantees when trimming fixtures, mocks or duplicate checks. Isolate shared state and wait for observable events. Never mask failures with sleeps, retries, weaker assertions or skipped tests. Leave production behavior untouched and report defects separately.

## Verify

Show the check distinguishes correct behavior from the target failure. Consider a known bad fixture, recorded failure order or authorized disposable mutation. For flakes, compare the triggering order with a control. For deletion, demonstrate the surviving check catches the fault.

## Evidence

Identify the protected behavior, production trace or contract, reproducible input and passing and failing observations. For mutations, confirm the approved digest and exact failing tests.
