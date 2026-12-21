# Product evidence across modes

Apply this protocol to every product defect repair and performance claim, regardless of mode. The leader selects the evidence below by observable impact and plans both sides before any edit. If the impact emerges during investigation, obtain the missing baseline first. A diagram, fault trace, or green test log alone cannot demonstrate a visible improvement.

## Define the product invariants

For imports, exports, serialization and data transfers, classify fields before editing. Establish the expected behavior from the consumer contract, an independent reader or direct source queries. Record why a field belongs to each class.

| Class | Observable check |
| --- | --- |
| Transferred content | Compare the source to the first artifact and the destination. Include nonempty values and nested data. Two identical exports can share the same loss. |
| Destination-owned state | Start with distinct source and destination identities. Check both after the operation, including existing destination data. |
| References | Query the resolved destination entity. Include a missing target and a matching name with a different identity when relevant. Check that rejected operations leave no partial writes. |
| Regenerable representation | Specify which fields can change and which semantic constraints remain. Require exact bytes or ordering wherever the contract promises them. |

The verifier challenges assumptions shared by the implementation and the replay. Check that a plausible wrong result fails for the intended reason. If a previous assertion conflicts with a newly established product contract, retain the original failure and compare both sides independently. Document every allowed difference before accepting a revised replay. Never discard a failing case just to restore a green result.

## Capture on the VM

1. Put the user action, fixture, expected outcome, capture format, and delivery route in each relevant brief. Use synthetic data and the product window only.
2. Assign a persistent private directory outside the checkout, keyed by run ID and cycle number. Give each role a separate output folder. Keep the files until delivery is confirmed.
3. Have the investigator or read-only baseline worker capture `before` on the confirmed parent SHA. A fresh verifier captures `after` on the [frozen candidate](candidate-tree.md). Match initial state, data, viewport, environment, and input. For different VMs, share approved copies and confirm comparable environments.
4. Record both identifiers, the scenario, replay steps, and file locations. Inspect the actual captures. Recapture a changed side if its revision changes. Never reconstruct a missing failure with a mockup.

| Change | Evidence for the reviewer |
| --- | --- |
| Visible defect | Matched screenshots, or real-time clips from the same trigger through the transient failure and correction |
| CLI, API, or headless defect | Side-by-side terminal captures, actual responses, or persisted state with the same input |
| Performance | Chart of repeated measurements on a common scale, units, sample counts, variation, absolute results, and relative change when defined |
| Perceptible latency | Add real-time clips from input to usable result when practical. Record separately from benchmark samples. |

## Hand off a bug replay

Include the following in the pi briefs. The investigator supplies the baseline, the implementer preserves it, and the verifier runs the same case against the frozen candidate.

| What to pass | What the verifier needs |
| --- | --- |
| Input | The fixture or deterministic generator, settings and seed. Identify which cases came from the reference implementation and which were constructed by hand. |
| Expected result | The contract or independent reference and how to obtain the expected values. Keep the expectation fixed across revisions. |
| Observed result | Each revision's actual output or state, stored separately with the build identity and command that produced it. |
| Verdict | The correctness assertion and the meaning of each exit status. Apply the same criterion to both revisions. It must fail on the parent for the diagnosed reason and pass on the candidate. |

If a detector exits zero when it finds the bug, label it as reproduction evidence. Check the expected output separately. Failed setup or a missing or incomplete capture makes the replay inconclusive. For differential replays, check the complete result on identical inputs. Keep the full comparison in scratch and use a short excerpt in the PR.

## Deliver to GitHub

- The verifier reruns the checks. The leader assembles the comparison under [evidence ownership](worker-protocol.md#evidence-ownership) and approves only evidence that supports the claim. Exclude secrets, private data, unrelated windows, and machine paths from shared material.
- For text comparisons, put the observed values directly under **Before / After** in the PR's verification section. A chart rendered from measured values can also be included inline. Keep source data in the cycle directory.
- For media, identify an existing authorized artifact destination and its upload command before editing. Give the publisher the exact approved files, destination, visibility, and reviewer audience. No other worker uploads files.
- The publisher uses the destination's existing uploader with a stable key such as `<run-id>/<cycle-num>/<tree-id>/before.png`. Reuse a matching upload after interruption. Never overwrite mismatched content or broaden access.
- Before opening the PR, return the resulting durable URLs. Check that a reviewer with the intended access can open each image or play each clip and that the content matches the approved artifact. A VM path or a link requiring the publisher's personal session is insufficient.
- Embed matching image URLs in the PR or link both videos with clear labels and a caption. Keep binaries out of the product branch. Inspect the published PR and report broken links to the leader.
- If evidence is missing or required media cannot be stored and verified, preserve artifacts and defer the PR. Inline comparisons need no media host. Do not advance the stack. Report the exact gap.
- The leader stores the comparison, artifact locations, URLs, and reproduction steps in the cycle's Logseq page. Include working links or the inline comparison in the final report.
