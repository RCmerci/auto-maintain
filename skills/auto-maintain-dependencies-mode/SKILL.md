---
name: auto-maintain-dependencies-mode
description: Use for assigned dependency removals, consolidation and upgrades.
---

# Maintain one dependency chain

## Investigate

Trace the dependency to its consumers. Look for duplicate versions, avoidable costs or a toolchain conflict. Check dynamic loading, plugins, generated code and optional exports before proposing removal. For an upgrade, identify the upstream change that solves the problem.

## Implement

Follow project version and package manager policies. Update affected consumers together. Regenerate managed lockfiles with the project tool and avoid unrelated resolutions.

## Verify

Recreate the build in isolation with the project's normal resolution process. Check the resolved graph against manifest changes. Exercise the consumer, including any optional path at risk.

## Evidence

Show the affected dependency paths, versions and concrete benefit. Explain transitive changes and any consumers you could not test.
