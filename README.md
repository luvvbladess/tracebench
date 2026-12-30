# tracebench

A small CLI for checking recorded traces from tool-using AI agents. The idea is to keep expected behavior separate from model output, so a change to a prompt or tool adapter can be checked without making another model call.

The checker runs offline. It reads two JSONL files, matches cases to traces by ID, checks tool calls, output fragments, latency and cost, and reports what changed. It does not collect traces itself.

## Run it

Python 3.10 or later. No runtime dependencies or API keys.

```sh
python -m tracebench examples/cases.jsonl examples/traces.jsonl
```

```text
PASS refund-policy
PASS shipment-status
PASS unknown-account

3 passed, 0 failed
```

For an installed CLI, run `python -m pip install .` and use `tracebench` instead of `python -m tracebench`.

## Fixtures

Each line in the cases file contains one expectation. Tool names are checked in order, including repeated or unexpected calls. Arguments are compared exactly when present. Leave the expected `args` field out to check only the tool name.

```json
{"id":"shipment-status","tools":[{"name":"lookup_order","args":{"order_id":"demo-204"}}],"contains":["in transit"],"excludes":["delivered"],"max_latency_ms":900,"max_cost_usd":0.004}
```

The recorded trace for that case:

```json
{"id":"shipment-status","tools":[{"name":"lookup_order","args":{"order_id":"demo-204"}}],"output":"Order demo-204 is in transit.","latency_ms":710,"cost_usd":0.003}
```

An exporting application should record the actual sequence of tool calls, the final output, elapsed milliseconds and the total cost in USD. Make sure costs use the same pricing convention across runs. The sample data in this repository is synthetic, including the performance and cost values.

Empty `tools` means that no calls should happen. `contains` and `excludes` are optional lists of case-sensitive literal fragments. Absolute limits are optional; their unit is explicit in the field name. Missing, extra or duplicate case IDs are reported rather than silently ignored.

## Compare a run

To check for performance regressions, add a previous run as a baseline:

```sh
python -m tracebench examples/cases.jsonl examples/traces.jsonl \
    --baseline examples/baseline.jsonl --latency-growth 15 --cost-growth 10
```

The limits are percentages over the baseline for each matching case. Zero is treated literally: any increase from a zero baseline fails. The absolute limits in the fixture still apply.

Try the deliberately broken example:

```sh
python -m tracebench examples/cases.jsonl examples/regressed.jsonl
```

It shows mismatched calls, missing evidence, unexpected output and exceeded budgets. Add `--json` for machine-readable results.

Exit codes: 0 if all checks pass, 1 for a regression, 2 for an invalid input or CLI usage error. This makes the command suitable for a CI job without writing a custom runner.

## Tests

```sh
python -m unittest discover -s tests -v
```

The workflow also runs the CLI against both example runs.

## What this does not check

Literal output checks are useful when the contract is concrete (a reference ID, a status, a warning), but they do not measure semantic answer quality. Latency can fluctuate, so capture representative runs before choosing tight thresholds. The checker deliberately does not pretend to infer whether an agent's answer is correct beyond the supplied expectations.

The code does not execute tools from a trace. Use redacted or synthetic trace exports: failures can print tool arguments and output fragments.
