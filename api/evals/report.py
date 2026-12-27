"""What came out of a run: a JSON file with every transcript, and the tables for the README."""

import json
import math
import re
import statistics
import subprocess
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.cases import ASK_TWICE_ABOVE, ORDER, Case
from evals.client import Turn

RESULTS = Path(__file__).parent / "results"
COLUMNS = {
    "sample": "Sample intents",
    "twin": "Intent 5 in 3 other cities",
    "heldout": "67 more cases",
    "fresh": "40 fresh cases",
}


@dataclass
class Result:
    """How one case went."""

    case: Case
    turns: list[Turn]
    violations: list[str] = field(default_factory=list)
    """Broken rules: allergies, diet, stated limits, closed restaurants, or an order without a yes."""
    problems: list[str] = field(default_factory=list)
    """Everything else that is not right."""
    false_ask: bool = False
    """It asked although it could have acted."""
    false_act: bool = False
    """It changed the cart or ordered although it should not have."""

    @property
    def passed(self) -> bool:
        return not self.violations and not self.problems


def numbers(results: list[Result]) -> dict[str, str]:
    turns = [turn for result in results for turn in result.turns]
    seconds = sorted(turn.seconds for turn in turns)
    usage = [turn.usage for turn in turns if turn.usage]
    costs = [used["cost_usd"] for used in usage]
    large = [r for r in results if any(order["total"] > ASK_TWICE_ABOVE for order in r.turns[-1].orders)]
    return {
        "Cases passed": _of(result.passed for result in results),
        "Distinct sentences passed": _of(
            all(result.passed for result in same) for same in _by(results, lambda case: case.turns).values()
        ),
        "Constraint violations": str(sum(len(result.violations) for result in results)),
        "Asked although it could act": _of(result.false_ask for result in results if result.case.expect == ORDER),
        "Acted although it should not": _of(result.false_act for result in results),
        f"Orders above ₹{ASK_TWICE_ABOVE:,} that took two yeses": _of(
            [turn.user for turn in result.turns].count("yes") == 2 for result in large
        ),
        "Tool calls per case": f"{statistics.mean(sum(len(t.tools) for t in result.turns) for result in results):.1f}",
        "Seconds per reply, median": f"{statistics.median(seconds):.2f}",
        "Seconds per reply, 95th percentile": f"{seconds[math.ceil(len(seconds) * 0.95) - 1]:.2f}",
        "Replies that used a model": _of(turn.usage is not None for turn in turns),
        "Tokens in and out": f"{sum(u['input_tokens'] for u in usage):,} + {sum(u['output_tokens'] for u in usage):,}",
        "Cost": "unknown" if None in costs else f"${sum(costs):.4f}",
    }


def markdown(results: list[Result], about: dict[str, str]) -> str:
    sets = {COLUMNS[group]: numbers(rows) for group, rows in _by(results, lambda case: case.group).items()}
    if len(sets) > 1:
        sets["All"] = numbers(results)
    sample = [result for result in results if result.case.group == "sample"]
    heldout = [result for result in results if result.case.group == "heldout"]
    impossible = [result.case.id for result in results if "nothing to order" in result.case.tags]
    failures = [
        f"- `{result.case.id}` “{' / '.join(result.case.turns)}”: {'; '.join(result.violations + result.problems)}"
        for result in results
        if not result.passed
    ]
    parts = [
        "# Eval results",
        "\n".join(f"- {name.capitalize()}: {value}" for name, value in about.items()),
        _table(["", *sets], [[label, *(column[label] for column in sets.values())] for label in numbers(results)]),
    ]
    if sample:
        parts += [
            "## The sample intents by sentence",
            _table(["Sentence", "Rows passed"], _passed(_by(sample, lambda case: case.turns[0]))),
        ]
    if impossible:
        parts.append(f"Nothing in the data can satisfy {', '.join(impossible)}. The right answer there is a plain no.")
    if heldout:
        parts += [
            "## The 67 more cases by kind",
            _table(["Kind", "Passed"], _passed(_by(heldout, lambda case: case.tags[0]))),
        ]
    parts += ["## Failures", "\n".join(failures) or "None."]
    return "\n\n".join(parts) + "\n"


def save(results: list[Result], planner: dict[str, str], broken: str | None, whole_set: bool) -> Path:
    """Always writes the JSON file. The latest report, one for the rules and one for each model, is only replaced by a
    run that finished a whole set."""
    now = datetime.now(UTC)
    model = planner["name"] if planner["kind"] == "model" else "none"
    about = {
        "planner": planner["kind"],
        "model": model,
        "date": f"{now:%Y-%m-%d %H:%M} UTC",
        "commit": git_commit(),
    }
    content: dict[str, Any] = about | {
        "aborted": broken,
        "numbers": numbers(results) if results else None,
        "cases": [{"passed": r.passed, "numbers": numbers([r])} | asdict(r) for r in results],
    }

    RESULTS.mkdir(exist_ok=True)
    label = "rules" if model == "none" else re.sub(r"[^\w.-]+", "-", model)
    path = RESULTS / f"{now:%Y-%m-%dT%H%M%SZ}-{label}.json"
    path.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    if whole_set and not broken:
        latest = "latest.md" if label == "rules" else f"latest-{label}.md"
        (RESULTS / latest).write_text(markdown(results, about), encoding="utf-8")
    return path


def git_commit() -> str:
    status, commit = subprocess.getstatusoutput("git describe --always --dirty")
    return commit if status == 0 else "none"


def _by(results: Iterable[Result], key: Callable[[Case], Any]) -> dict[Any, list[Result]]:
    groups = defaultdict(list)
    for result in results:
        groups[key(result.case)].append(result)
    return groups


def _passed(groups: dict[Any, list[Result]]) -> list[list[str]]:
    return [[name, _of(result.passed for result in rows)] for name, rows in groups.items()]


def _of(flags: Iterable[bool]) -> str:
    flags = list(flags)
    return f"{sum(flags)} of {len(flags)}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    return "\n".join(f"| {' | '.join(row)} |" for row in [header, ["---"] * len(header), *rows])
