import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class InputError(ValueError):
    pass


def required_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{label} must be a non-empty string")
    return value


def number(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise InputError(f"{label} must be a finite non-negative number")
    return float(value)


def string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list):
        raise InputError(f"{label} must be a list")
    return [required_string(item, label) for item in value]


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any] | None

    @classmethod
    def parse(cls, value: Any, *, expected: bool) -> "ToolCall":
        if not isinstance(value, dict):
            raise InputError("tool call must be an object")
        name = required_string(value.get("name"), "tool name")
        args = value.get("args")
        if "args" in value or not expected:
            if not isinstance(args, dict):
                raise InputError("tool args must be an object")
        return cls(name, args)


def calls(value: Any, *, expected: bool) -> list[ToolCall]:
    if not isinstance(value, list):
        raise InputError("tools must be a list")
    return [ToolCall.parse(item, expected=expected) for item in value]


@dataclass(frozen=True)
class Case:
    id: str
    tools: list[ToolCall]
    contains: list[str]
    excludes: list[str]
    max_latency_ms: float | None
    max_cost_usd: float | None

    @classmethod
    def parse(cls, value: dict) -> "Case":
        return cls(
            required_string(value.get("id"), "id"),
            calls(value.get("tools"), expected=True),
            string_list(value.get("contains", []), "contains"),
            string_list(value.get("excludes", []), "excludes"),
            number(value["max_latency_ms"], "max_latency_ms")
            if "max_latency_ms" in value else None,
            number(value["max_cost_usd"], "max_cost_usd")
            if "max_cost_usd" in value else None,
        )


@dataclass(frozen=True)
class Trace:
    id: str
    tools: list[ToolCall]
    output: str
    latency_ms: float
    cost_usd: float

    @classmethod
    def parse(cls, value: dict) -> "Trace":
        output = value.get("output")
        if not isinstance(output, str):
            raise InputError("output must be a string")
        return cls(
            required_string(value.get("id"), "id"),
            calls(value.get("tools"), expected=False),
            output,
            number(value.get("latency_ms"), "latency_ms"),
            number(value.get("cost_usd"), "cost_usd"),
        )


def _invalid_constant(value: str):
    raise InputError(f"invalid JSON number: {value}")


def load_jsonl(path: Path, parser):
    rows = {}
    try:
        with path.open(encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line, parse_constant=_invalid_constant)
                    if not isinstance(value, dict):
                        raise InputError("expected an object")
                    item = parser(value)
                    if item.id in rows:
                        raise InputError(f"duplicate id {item.id!r}")
                    rows[item.id] = item
                except (ValueError, OverflowError) as exc:
                    raise InputError(f"{path}:{lineno}: {exc}") from exc
    except (OSError, UnicodeError) as exc:
        raise InputError(f"{path}: {exc}") from exc
    if not rows:
        raise InputError(f"{path}: no records")
    return rows
