import argparse
import json
import sys
from pathlib import Path

from .checks import compare
from .model import Case, InputError, Trace, load_jsonl, number


def percentage(value: str) -> float:
    try:
        return number(float(value), "percentage")
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check recorded agent traces against fixtures.")
    parser.add_argument("cases", type=Path, help="JSONL file of expectations")
    parser.add_argument("traces", type=Path, help="JSONL file of recorded traces")
    parser.add_argument("--baseline", type=Path, help="previous trace run")
    parser.add_argument("--latency-growth", type=percentage, default=20,
                        help="maximum latency increase over baseline, in percent (default: 20)")
    parser.add_argument("--cost-growth", type=percentage, default=20,
                        help="maximum cost increase over baseline, in percent (default: 20)")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args(argv)
    try:
        cases = load_jsonl(args.cases, Case.parse)
        traces = load_jsonl(args.traces, Trace.parse)
        baseline = load_jsonl(args.baseline, Trace.parse) if args.baseline else None
    except InputError as exc:
        print(f"tracebench: {exc}", file=sys.stderr)
        return 2

    results = compare(cases, traces, baseline, args.latency_growth, args.cost_growth)
    failures = sum(not result.passed for result in results)
    if args.json:
        print(json.dumps({"passed": len(results) - failures, "failed": failures,
                          "results": [{"id": item.id, "passed": item.passed,
                                       "failures": item.failures} for item in results]},
                         ensure_ascii=False, indent=2))
    else:
        for item in results:
            print(f"{'PASS' if item.passed else 'FAIL'} {item.id}")
            for failure in item.failures:
                print(f"  {failure}")
        print(f"\n{len(results) - failures} passed, {failures} failed")
    return int(bool(failures))
