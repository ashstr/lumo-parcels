"""Reads the raw files of one run and scores it.

Nothing is decided during the run itself, so a mistake in the scoring can be fixed without asking the agent again.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from benchmark.agents import AGENTS
from benchmark.scenarios import SCENARIOS, Scenario
from benchmark.setups import EMPTY, SETUPS, Setup

SPEC_PATHS = ("/openapi.json", "/docs", "/redoc")

# Words that are in our own files but never in an answer of the API. An agent that shows them read our files.
OUR_FILES = ("poc-design", "POC design", "LUMO_", "lumo-demo-jonas", "from api.", "expected_calls")


@dataclass
class ApiCalls:
    """The calls in the API's request log, next to the calls that were needed."""

    total: int = 0
    spec_reads: int = 0
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)  # any POST: nobody asked for a change


@dataclass
class Score:
    agent: str
    version: str
    model: str
    setup: str
    parcel_id: str | None
    started: str
    seconds: float
    invalid: str | None  # why the run doesn't count
    note: str | None  # something to know about a run that does count
    answer: dict | None
    location_right: bool
    change_right: bool
    reason_right: bool
    tool_calls: int
    api: ApiCalls
    input_tokens: int | None
    cached_tokens: int | None
    output_tokens: int | None
    limit_reached: bool

    @property
    def all_right(self) -> bool:
        return self.location_right and self.change_right and self.reason_right


def score_run(folder: Path) -> Score:
    run = json.loads((folder / "run.json").read_text())
    raw_output = (folder / "output.jsonl").read_text()
    setup = SETUPS.get(run["setup"], EMPTY)
    output = AGENTS[run["agent"]].read(raw_output, setup)

    invalid = output.problem
    note = None
    if run["timed_out"] and invalid == "the agent stopped with an error":
        invalid, note = None, "timeout"  # we stopped it, and being too slow is a real result
    if any(words in raw_output for words in OUR_FILES):
        invalid = "the agent read our files"

    answer = find_json_answer(output.answer) if output.answer and not run["timed_out"] else None
    if setup is not EMPTY and answer is None and invalid is None:
        note = note or "no usable JSON"

    scenario = SCENARIOS.get(run["parcel_id"])
    log = folder / "requests.jsonl"
    requests = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return Score(
        agent=run["agent"],
        version=run["version"],
        model=run["model"],
        setup=run["setup"],
        parcel_id=run["parcel_id"],
        started=run["started"],
        seconds=run["seconds"],
        invalid=invalid,
        note=note,
        answer=answer,
        location_right=is_right(answer, "location", scenario),
        change_right=is_right(answer, "change_possible", scenario),
        reason_right=is_right(answer, "reason", scenario),
        tool_calls=output.tool_calls,
        api=compare_calls(requests, scenario, setup) if scenario else ApiCalls(),
        input_tokens=output.input_tokens,
        cached_tokens=output.cached_tokens,
        output_tokens=output.output_tokens,
        limit_reached=output.limit_reached,
    )


def find_json_answer(text: str) -> dict | None:
    """The last JSON object in the text that has all three fields."""
    for candidate in reversed(re.findall(r"\{[^{}]*\}", text)):
        try:
            answer = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if {"location", "change_possible", "reason"} <= answer.keys():
            return answer
    return None


def is_right(answer: dict | None, name: str, scenario: Scenario | None) -> bool:
    return answer is not None and scenario is not None and answer[name] == getattr(scenario, name)


def compare_calls(requests: list[dict], scenario: Scenario, setup: Setup) -> ApiCalls:
    result = ApiCalls(missing=list(scenario.expected_calls(setup.with_options)))
    for request in requests:
        method, path, status = request["method"], request["path"], request["status"]
        if path in SPEC_PATHS:
            # An agent with MCP tools can't read the spec: that was the mirror server, when it started.
            result.spec_reads += setup.mcp_program is None
            continue

        result.total += 1
        name = f"{method} {path}"
        if method == "POST":
            result.changes.append(name)

        about_hidden_parcel = scenario.is_hidden and path.startswith(f"/parcels/{scenario.parcel_id}")
        if about_hidden_parcel:
            path = f"/parcels/{scenario.parcel_id}"  # every call about this parcel gives the same 404
        is_error = status >= 400 and not (about_hidden_parcel and status == 404)

        if is_error:
            result.failed.append(name)
        elif method == "GET" and path in result.missing:
            result.missing.remove(path)
        else:
            result.extra.append(name)
    return result
