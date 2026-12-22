---
name: auto-maintain-dependencies-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify justified dependency removals, consolidation, or upgrades.
---

# Maintain one dependency chain

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Trace direct and transitive edges. Check duplicate versions, unused packages, standard library alternatives, and documented toolchain conflicts.
- Before removal, inspect dynamic imports, runtime loading, plugins, generated code, package exports, and optional consumers. Apply `$blast-radius` to the most consequential assumption.
- Compare build, distribution, and maintenance costs. Use `$benchmark-checklist` for measured claims. For upgrades, identify the needed behavior and relevant upstream change.

## Implement

- Follow the repository's manifest, package manager, version, and lockfile policies. Use `$principle-subtract-before-you-add` to prefer a smaller dependency set when behavior permits.
- Update affected consumers together. Regenerate only managed lockfiles using the project tool. Avoid unrelated resolutions, compatibility layers, and new tooling conventions.

## Verify

- Recreate the affected build in isolation using the project's normal dependency resolution. Use locked installation only where supported and expected.
- Check the resolved graph and manifest diff. Explain transitive changes and unexpected drift. Exercise the actual consumer, including the optional path at risk.

## Evidence

Use `verification.py compare` on the assigned package and version maps and `files` on locked inputs. Determine whether the observed graph changes are necessary by tracing consumers.

Show before/after versions and paths, the concrete benefit, installation and build results, and consumer evidence. For removal, show how you ruled out indirect use.

## Skip when

Skip version chasing and unproven removals. Report unavailable registries, missing toolchains, or untested consumers as verification limits.
