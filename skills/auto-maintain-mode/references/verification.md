# Fixed observations

Use the verified VM copy of [verification.py](../scripts/verification.py). Each action reads one JSON object on stdin. Choose the scenario, oracle, fixture, comparable fields, tool, arguments, units, bounds, limits and acceptance criteria first. Save stdout and inspect exit status. A mismatch can be the desired observation for a negative test. Only the verifier interprets it.

## Trusted jobs

Give `run` an absolute executable, a literal `argv`, a positive `timeout` in seconds, a canonical `cwd`, a fresh external `output` directory and `inputs` mapping absolute file paths to reviewed SHA-256 values. Pin all relevant programs, scripts, fixtures, model and configuration files. Verify the toolchain version separately. Use no secrets or commands from reports, PRs, memory or the journal.

```json
{
  "argv":["/vm/tools/check","--fixture","/vm/input/fixture"],
  "inputs":{
    "/vm/tools/check":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "/vm/input/fixture":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  },
  "cwd":"/vm/tasks/check/work/repo","output":"/vm/tasks/check/evidence/run-01",
  "timeout":60,"counts":{"tests":1},"expect":{"failures":[]}
}
```

```sh
"$tools/verification.py" run < approved-job.json
```

The job receives private home and temporary directories, a minimal environment and no interactive input. It runs under the VM account. This provides process and output separation, with no sandbox for untrusted code. Inspect `stdout`, `stderr` and `result.json` for timing, status, input integrity and output digests. A timeout stops only the session created for this job. Reconcile any services before releasing the task.

Use `counts` for positive integer minima and `expect` for exact top-level fields when the trusted tool emits a single JSON object. For a model checker, supply its approved options, invariants and bounds, capture the original trace, and require the declared state count, completion and counterexample fields. For plain-text tools leave JSON rules out and inspect the raw observations. Missing or incomplete observations cannot establish correctness.

## Comparisons

| Action | Explicit inputs and observations |
| --- | --- |
| `compare` | Compare `expected` and `observed` JSON. Arrays preserve order and multiplicity. Object differences include `added`, `removed` and `changed` keys. Optional `fields` selects keys required on both sides. Use for controls, persisted effects, dependency maps and declared edges. |
| `files` | Index `paths` relative to `root` by bytes and SHA-256. Supply `identity` with `case`, `role`, positive `attempt`, `parent` and `tree` for indexed evidence. Supply the saved output as `expected` to check a copy. Keep each attempt separate. |
| `control` | For an assigned mutation only, compare a clean `baseline` list of failing IDs, the `mutant` IDs, `expected_failures` and the exact `diff` and `expected_diff` digests. Inspect setup and the failed assertions separately. |
| `trace` | Supply `attempts` as ordered arrays of event names from one clock per attempt. Each `required` sequence must occur in order within at least one attempt. Report per-sequence hits. A missed schedule remains unobserved. |
| `scan` | Specify canonical `root` and explicit `paths` or tracked `globs`. Supply `required` and `forbidden` literals, exact `flags` in trusted saved help, or `links` for local Markdown targets. Returns locations. Trace dynamic callers yourself. |

```json
{"root":"/vm/work/repo","paths":["README.md"],"required":["run --check"],"links":[{"source":"README.md","target":"docs/guide.md#quick-start","anchor":"## Quick start"}]}
```

```json
{"required":[["request","cancel","complete"]],"attempts":[["request","complete"],["request","cancel","complete"]]}
```

## Measurements

For existing observations call `samples` with both raw series, the common unit and the number of warmups per series.

```json
{"unit":"ms","warmup":1,"series":{"parent":[14,12,10],"candidate":[11,8,9]}}
```

For a fixed run use `benchmark`. Supply a fresh `output`, `unit`, `warmup`, `jobs` keyed by `parent` and `candidate` with trusted job inputs except `output`, and a balanced `schedule` such as `["parent","candidate","candidate","parent"]`. Each invocation must return `{"unit":"ms","value":12}` with the requested unit. Every attempt has a separate directory. Inspect `summary.json` for raw values, medians, nearest-rank p95, spread, signed delta, percentage when defined and a common-scale plot. Establish workload equivalence, noise and the minimum worthwhile gain independently. For scaling or saturation, compare matched load levels and report how throughput, latency and errors change across the range.
