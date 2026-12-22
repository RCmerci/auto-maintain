---
name: auto-maintain-docs-mode
description: Use in an assigned auto-maintain cycle to investigate, implement, or verify corrections, deletions, consolidation, or completion of project documentation.
---

# Help a reader finish a real task

Under `$poteto-mode`, follow your assigned role and supply only its share of the cycle evidence. Only implementers may edit scoped files. Never delegate, publish, or switch modes.

## Investigate

- Pick a reader and task. Compare the README, CLI help, API reference, and examples against the current implementation and documented intent.
- Follow a first install or common workflow. Find the first missing prerequisite, stale claim, duplicate instruction, or unnecessary detour.
- Distinguish stale prose from a product violating its contract. Return suspected defects to the leader.

## Implement

- Use `$technical-writing` to correct, remove, simplify, consolidate, or fill a demonstrated gap. Use `$unslop` for the final edit.
- Edit the authoritative English source. Preserve useful anchors, direct readers to one source, and regenerate derived files only through the project's generator.

## Verify

- Start from the stated prerequisites in a disposable environment. Run the affected installation steps and examples. Compare actual output to the stated result.
- Check links, references to removed pages, and consistency with help and API behavior. Inspect destructive or publishing steps without running them.

## Evidence

Use `verification.py scan` on declared local links, headings, examples and saved command help. Judge whether the documented procedure works for the intended reader.

Identify the reader's obstacle and the exact source of truth. Show the revised path and observed result. Separate executed checks from inspected steps.

## Skip when

Leave accurate, usable material alone. Avoid speculative documentation, blanket symbol descriptions, and wording churn without a concrete reader benefit.
