import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tracebench.checks import check_case, compare
from tracebench.cli import main
from tracebench.model import Case, InputError, Trace, load_jsonl

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def case(**changes):
    return Case.parse({"id": "test", "tools": [{"name": "lookup"}],
                       "contains": ["ok"], "excludes": ["error"],
                       "max_latency_ms": 500, "max_cost_usd": .01, **changes})


def trace(**changes):
    return Trace.parse({"id": "test", "tools": [{"name": "lookup", "args": {"q": "x"}}],
                        "output": "ok", "latency_ms": 300, "cost_usd": .005, **changes})


class Checks(unittest.TestCase):
    def test_expected_args_optional(self):
        self.assertTrue(check_case(case(), trace()).passed)

    def test_exact_args(self):
        expected = case(tools=[{"name": "lookup", "args": {"q": "y"}}])
        self.assertIn("expected args", check_case(expected, trace()).failures[0])

    def test_unexpected_tool_or_order(self):
        result = check_case(case(), trace(tools=[
            {"name": "write", "args": {}}, {"name": "lookup", "args": {"q": "x"}}
        ]))
        self.assertIn("tool sequence", result.failures[0])

    def test_collects_all_failures(self):
        result = check_case(case(), trace(output="error", latency_ms=501, cost_usd=.02))
        self.assertEqual(len(result.failures), 4)

    def test_equal_budget_passes(self):
        self.assertTrue(check_case(case(), trace(latency_ms=500, cost_usd=.01)).passed)

    def test_baseline_limits(self):
        before = trace(latency_ms=200, cost_usd=.001)
        result = check_case(case(), trace(), before, latency_growth=25, cost_growth=50)
        self.assertEqual(len(result.failures), 2)
        self.assertTrue(all("baseline" in error for error in result.failures))

    def test_zero_baseline(self):
        result = check_case(case(), trace(), trace(latency_ms=0, cost_usd=0))
        self.assertEqual(len(result.failures), 2)

    def test_missing_and_unexpected_ids(self):
        results = compare({"test": case()}, {"other": trace(id="other")})
        self.assertEqual([r.failures for r in results],
                         [["missing trace"], ["unexpected trace"]])

    def test_missing_baseline(self):
        self.assertEqual(compare({"test": case()}, {"test": trace()}, {})[0].failures,
                         ["missing baseline trace"])


class Inputs(unittest.TestCase):
    def test_bad_number(self):
        for value in (True, -1, "20", float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaises(InputError):
                trace(latency_ms=value)

    def test_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.jsonl"
            text = '{"id":"test","tools":[]}\n'
            path.write_text(text * 2)
            with self.assertRaisesRegex(InputError, r":2: duplicate id"):
                load_jsonl(path, Case.parse)

    def test_input_error_has_line_number(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jsonl"
            path.write_text('\n{"id":"test", "tools": NaN}\n')
            with self.assertRaisesRegex(InputError, r":2: invalid JSON number"):
                load_jsonl(path, Case.parse)


class CLI(unittest.TestCase):
    def call(self, filename, *options):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = main([str(EXAMPLES / "cases.jsonl"),
                         str(EXAMPLES / filename), *options])
        return code, out.getvalue(), err.getvalue()

    def test_valid_report(self):
        code, output, _ = self.call("traces.jsonl", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["passed"], 3)

    def test_failed_report(self):
        code, output, _ = self.call("regressed.jsonl", "--baseline",
                                    str(EXAMPLES / "baseline.jsonl"))
        self.assertEqual(code, 1)
        self.assertIn("2 failed", output)
        self.assertIn("forbidden text", output)

    def test_missing_file(self):
        code, _, error = self.call("missing.jsonl")
        self.assertEqual(code, 2)
        self.assertIn("missing.jsonl", error)


if __name__ == "__main__":
    unittest.main()
