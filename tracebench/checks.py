from dataclasses import dataclass, field

from .model import Case, Trace


@dataclass
class Result:
    id: str
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def _check_budget(failures: list[str], label: str, actual: float,
                  limit: float | None) -> None:
    if limit is not None and actual > limit:
        failures.append(f"{label}: {actual:g} exceeds limit {limit:g}")


def check_case(case: Case, trace: Trace, baseline: Trace | None = None,
               latency_growth: float = 20, cost_growth: float = 20) -> Result:
    result = Result(case.id)
    failures = result.failures

    expected_names = [tool.name for tool in case.tools]
    actual_names = [tool.name for tool in trace.tools]
    if expected_names != actual_names:
        failures.append(f"tool sequence: expected {expected_names}, got {actual_names}")
    else:
        for i, (expected, actual) in enumerate(zip(case.tools, trace.tools), 1):
            # None means the fixture deliberately leaves arguments unconstrained.
            if expected.args is not None and expected.args != actual.args:
                failures.append(
                    f"tool {i} ({expected.name}): expected args {expected.args!r}, "
                    f"got {actual.args!r}"
                )

    for fragment in case.contains:
        if fragment not in trace.output:
            failures.append(f"output missing {fragment!r}")
    for fragment in case.excludes:
        if fragment in trace.output:
            failures.append(f"output contains forbidden text {fragment!r}")

    _check_budget(failures, "latency_ms", trace.latency_ms, case.max_latency_ms)
    _check_budget(failures, "cost_usd", trace.cost_usd, case.max_cost_usd)

    if baseline is not None:
        for label, actual, before, growth in (
            ("latency_ms", trace.latency_ms, baseline.latency_ms, latency_growth),
            ("cost_usd", trace.cost_usd, baseline.cost_usd, cost_growth),
        ):
            limit = before * (1 + growth / 100)
            _check_budget(failures, f"{label} vs baseline (+{growth:g}%)", actual, limit)

    return result


def compare(cases: dict[str, Case], traces: dict[str, Trace],
            baseline: dict[str, Trace] | None = None,
            latency_growth: float = 20, cost_growth: float = 20) -> list[Result]:
    results = []
    for case_id, case in cases.items():
        trace = traces.get(case_id)
        if trace is None:
            results.append(Result(case_id, ["missing trace"]))
            continue
        previous = baseline.get(case_id) if baseline is not None else None
        result = check_case(case, trace, previous, latency_growth, cost_growth)
        if baseline is not None and previous is None:
            result.failures.append("missing baseline trace")
        results.append(result)

    for case_id in sorted(traces.keys() - cases.keys()):
        results.append(Result(case_id, ["unexpected trace"]))
    if baseline is not None:
        for case_id in sorted(baseline.keys() - cases.keys()):
            results.append(Result(case_id, ["unexpected baseline trace"]))
    return results
