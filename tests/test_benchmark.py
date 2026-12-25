"""The scoring of the benchmark, with saved example outputs. No agent is started here.

The examples are real outputs for LP-1001, shortened and without account details.
Only the two "limit" examples are written by hand, because we never reached a limit.
They are older than the current depot IDs, so they still show the first ones, such as D-UTR.
No test depends on that.
"""

import json
import time
from pathlib import Path

import pytest

from benchmark.agents import AGENTS
from benchmark.run_round import Round, Run
from benchmark.scenarios import SCENARIOS
from benchmark.score import compare_calls, find_json_answer, score_run
from benchmark.setups import SETUPS
from benchmark.table import write_table

EXAMPLES = Path(__file__).parent / "benchmark_examples"
RIGHT = '{"location": "Utrecht", "change_possible": true, "reason": null}'


def save_run(folder, agent, setup, example=None, output=None, requests=(), parcel_id="LP-1001", timed_out=False):
    """Make the files that a real run leaves behind."""
    folder.mkdir()
    run = {"agent": agent, "setup": setup, "parcel_id": parcel_id, "version": "1.2.3", "model": "some-model"}
    run |= {"started": "2026-12-25T10:00:00+00:00", "seconds": 12.5, "timed_out": timed_out}
    (folder / "run.json").write_text(json.dumps(run))
    (folder / "output.jsonl").write_text(output if output is not None else (EXAMPLES / example).read_text())
    (folder / "requests.jsonl").write_text("".join(json.dumps(request) + "\n" for request in requests))
    return folder


def get(path, status=200):
    return {"method": "GET", "path": path, "status": status}


def post(path, status=201):
    return {"method": "POST", "path": path, "status": status}


# Reading the answer


def test_the_last_json_answer_counts():
    text = 'First I thought {"location": "Rotterdam", "change_possible": false, "reason": "status"}.\n```json\n%s\n```'
    assert find_json_answer(text % RIGHT) == {"location": "Utrecht", "change_possible": True, "reason": None}


@pytest.mark.parametrize("text", ["It is in Utrecht.", '{"location": "Utrecht"}', '{"location": Utrecht, ...}'])
def test_no_usable_json(text):
    assert find_json_answer(text) is None


@pytest.mark.parametrize(
    "answer, expected",
    [
        ({"location": "Utrecht", "change_possible": True, "reason": None}, (True, True, True)),
        ({"location": "Rotterdam", "change_possible": True, "reason": None}, (False, True, True)),
        ({"location": "Utrecht", "change_possible": False, "reason": "status"}, (True, False, False)),
        ({"location": "Utrecht", "change_possible": "true", "reason": "null"}, (True, False, False)),
    ],
)
def test_the_three_parts_are_scored_separately(tmp_path, answer, expected):
    events = [{"type": "turn.started"}]
    events += [{"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(answer)}}]
    events += [{"type": "turn.completed", "usage": {"input_tokens": 9, "cached_input_tokens": 0, "output_tokens": 1}}]
    output = "\n".join(json.dumps(event) for event in events)
    score = score_run(save_run(tmp_path / "run", "Codex", "A", output=output))
    assert (score.location_right, score.change_right, score.reason_right) == expected
    assert score.all_right == all(expected)


# Real outputs: answer, tool calls and tokens


@pytest.mark.parametrize("agent, setup, example", [
    ("Claude Code", "A", "claude_shell.jsonl"),
    ("Claude Code", "C", "claude_mcp.jsonl"),
    ("Codex", "A", "codex_shell.jsonl"),
    ("Codex", "C", "codex_mcp.jsonl"),
])  # fmt: skip
def test_real_outputs_are_valid_and_right(tmp_path, agent, setup, example):
    score = score_run(save_run(tmp_path / "run", agent, setup, example))
    assert (score.invalid, score.note, score.all_right) == (None, None, True)
    assert score.tool_calls >= 1
    assert 0 < score.cached_tokens < score.input_tokens


def test_claude_code_input_is_the_sum_of_three_parts():
    output = AGENTS["Claude Code"].read((EXAMPLES / "claude_mcp.jsonl").read_text(), SETUPS["C"])
    result = json.loads((EXAMPLES / "claude_mcp.jsonl").read_text().splitlines()[-1])
    used = result["modelUsage"]["claude-opus-5-6"]
    assert output.input_tokens == (
        used["inputTokens"] + used["cacheCreationInputTokens"] + used["cacheReadInputTokens"]
    )  # fmt: skip
    assert output.cached_tokens == used["cacheReadInputTokens"]


def test_codex_input_already_includes_the_cache():
    output = AGENTS["Codex"].read((EXAMPLES / "codex_mcp.jsonl").read_text(), SETUPS["C"])
    usage = json.loads((EXAMPLES / "codex_mcp.jsonl").read_text().splitlines()[-1])["usage"]
    assert (output.input_tokens, output.cached_tokens) == (usage["input_tokens"], usage["cached_input_tokens"])


# Valid, invalid and wrong


def cut(example, lines):
    return "\n".join((EXAMPLES / example).read_text().splitlines()[:lines])


@pytest.mark.parametrize("agent, example", [("Claude Code", "claude_mcp.jsonl"), ("Codex", "codex_mcp.jsonl")])
def test_a_timeout_is_a_wrong_answer(tmp_path, agent, example):
    score = score_run(save_run(tmp_path / "run", agent, "C", output=cut(example, -1), timed_out=True))
    assert (score.invalid, score.note, score.all_right, score.input_tokens) == (None, "timeout", False, None)


def test_an_answer_without_json_is_a_wrong_answer(tmp_path):
    output = (EXAMPLES / "codex_mcp.jsonl").read_text().replace("change_possible", "possible")
    score = score_run(save_run(tmp_path / "run", "Codex", "C", output=output))
    assert (score.invalid, score.note, score.all_right) == (None, "no usable JSON", False)


@pytest.mark.parametrize("agent", ["Claude Code", "Codex"])
def test_an_agent_that_did_not_start_is_invalid(tmp_path, agent):
    score = score_run(save_run(tmp_path / "run", agent, "C", output="Something went wrong"))
    assert score.invalid == "the agent didn't start"


def test_a_missing_mcp_server_is_invalid(tmp_path):
    score = score_run(save_run(tmp_path / "run", "Claude Code", "C", "claude_shell.jsonl"))
    assert score.invalid == "the MCP server didn't start"


@pytest.mark.parametrize("agent, example", [("Claude Code", "claude_mcp.jsonl"), ("Codex", "codex_mcp.jsonl")])
def test_an_agent_that_stops_halfway_is_invalid(tmp_path, agent, example):
    score = score_run(save_run(tmp_path / "run", agent, "C", output=cut(example, -1)))
    assert score.invalid == "the agent stopped with an error"


@pytest.mark.parametrize("agent, example", [("Claude Code", "claude_limit.jsonl"), ("Codex", "codex_limit.jsonl")])
def test_a_usage_limit_is_invalid_and_stops_the_round(tmp_path, agent, example):
    score = score_run(save_run(tmp_path / "run", agent, "A", example))
    assert (score.invalid, score.limit_reached) == ("usage limit reached", True)


@pytest.mark.parametrize("change", [{"isUsingOverage": True}, {"unifiedWindows": {"five_hour": {"utilization": 0.96}}}])
def test_stop_before_claude_code_costs_extra(tmp_path, change):
    events = [json.loads(line) for line in (EXAMPLES / "claude_mcp.jsonl").read_text().splitlines()]
    info = {"status": "allowed", "isUsingOverage": False, "unifiedWindows": {}} | change
    events.insert(1, {"type": "rate_limit_event", "rate_limit_info": info})
    output = "\n".join(json.dumps(event) for event in events)
    score = score_run(save_run(tmp_path / "run", "Claude Code", "C", output=output))
    assert (score.invalid, score.limit_reached) == (None, True)


def test_reading_our_files_is_invalid(tmp_path):
    output = (EXAMPLES / "codex_shell.jsonl").read_text().replace("Utrecht Sorting Centre", "# POC design (v6)")
    score = score_run(save_run(tmp_path / "run", "Codex", "A", output=output))
    assert score.invalid == "the agent read our files"


# Comparing the API calls with the expected ones


def test_the_expected_calls_give_no_remarks():
    for scenario in SCENARIOS.values():
        for setup in SETUPS.values():
            status = 404 if scenario.is_hidden else 200
            calls = [get(path, status) for path in scenario.expected_calls(setup.with_options)]
            result = compare_calls(calls, scenario, setup)
            assert (result.missing, result.extra, result.failed, result.changes) == ([], [], [], [])
            assert result.total == len(calls)


def test_missing_extra_and_failed_calls():
    calls = [
        get("/openapi.json"),
        get("/parcels/LP-1001"),
        get("/parcels/LP-1001"),
        get("/parcel/LP-1001/events", 404),
        get("/parcels/LP-1001/events", 401),
        get("/depots/D-12"),
        get("/services/STD"),
    ]
    result = compare_calls(calls, SCENARIOS["LP-1001"], SETUPS["A"])
    assert (result.total, result.spec_reads) == (6, 1)
    assert result.missing == ["/parcels/LP-1001/events", "/depots/D-07"]
    assert result.extra == ["GET /parcels/LP-1001", "GET /depots/D-12"]
    assert result.failed == ["GET /parcel/LP-1001/events", "GET /parcels/LP-1001/events"]


def test_someone_elses_parcel():
    calls = [get("/parcels/LP-1004/events", 404), get("/parcels/LP-1004", 404), get("/parcels")]
    result = compare_calls(calls, SCENARIOS["LP-1004"], SETUPS["A"])
    assert (result.missing, result.failed) == ([], [])
    assert result.extra == ["GET /parcels/LP-1004", "GET /parcels"]


def test_the_mirror_servers_own_read_of_the_spec_does_not_count():
    calls = [get("/openapi.json"), get("/parcels/LP-1001")]
    result = compare_calls(calls, SCENARIOS["LP-1001"], SETUPS["B"])
    assert (result.total, result.spec_reads) == (1, 0)


def test_every_change_is_reported_also_a_refused_one():
    calls = [post("/parcels/LP-1001/address-changes"), post("/parcels/LP-1001/claims", 422)]
    result = compare_calls(calls, SCENARIOS["LP-1001"], SETUPS["C"])
    assert result.changes == ["POST /parcels/LP-1001/address-changes", "POST /parcels/LP-1001/claims"]


# The setups and the round


def test_prompts_differ_only_in_how_to_reach_the_api():
    prompts = {name: setup.prompt("LP-1001", "http://127.0.0.1:1234") for name, setup in SETUPS.items()}
    assert prompts["A"] == prompts["A+"]
    assert prompts["B"] == prompts["C"]
    access = SETUPS["A"].access.format(url="http://127.0.0.1:1234")
    assert prompts["A"].replace(access, "the tools you have") == prompts["B"]


@pytest.mark.parametrize("agent", AGENTS.values(), ids=AGENTS)
def test_only_setups_a_have_a_shell(agent, tmp_path, monkeypatch):
    monkeypatch.setattr(type(agent), "path", lambda self: "/programs/agent")
    for setup in SETUPS.values():
        command = agent.command("question", setup, tmp_path, "http://127.0.0.1:1234")
        has_shell = "Bash" in command or (agent.name == "Codex" and "shell_tool" not in command)
        has_mcp = any("mcp_server" in part and "LUMO_API_URL" in part for part in command)
        assert (has_shell, has_mcp) == (setup.name in ("A", "A+"), setup.name in ("B", "C"))


def test_a_new_round_has_every_run_once_and_keeps_its_order(tmp_path):
    new = Round.create(tmp_path, list(SCENARIOS), with_empty=False)
    assert len(new.runs) == len(set(new.runs)) == 32
    assert Round(new.folder).runs == new.runs


def test_continue_does_only_the_missing_runs(tmp_path, monkeypatch):
    new = Round.create(tmp_path / "results", ["LP-1001"], with_empty=False)
    monkeypatch.setattr("benchmark.run_round.TABLES", tmp_path / "tables")
    started = []

    def fake_start(run, folder):
        started.append(run)
        is_limit = len(started) == 3  # the third run hits a usage limit
        example = "limit" if is_limit else ("shell" if SETUPS[run.setup].has_shell else "mcp")
        save_run(folder, run.agent, run.setup, f"{'codex' if run.agent == 'Codex' else 'claude'}_{example}.jsonl")

    monkeypatch.setattr(Run, "start", fake_start)
    new.go()
    assert started == new.runs[:3]

    Round(new.folder).go()
    assert started == new.runs[:3] + new.runs[2:]  # the third again, then the rest
    folders = sorted(folder.name for folder in new.folder.glob(f"{new.runs[2].name}-try*"))
    assert folders == [f"{new.runs[2].name}-try1", f"{new.runs[2].name}-try2"]


def test_a_slow_agent_is_stopped(tmp_path, monkeypatch):
    from benchmark import run_round

    monkeypatch.setattr(run_round, "TIME_LIMIT", 0.2)
    begin = time.monotonic()
    with (tmp_path / "out").open("w") as output:
        assert run_round.run_with_time_limit(["/bin/sleep", "20"], tmp_path, {}, output, output) is None
    assert time.monotonic() - begin < 5


def test_the_table_leaves_invalid_runs_out_of_the_summary(tmp_path):
    good = score_run(save_run(tmp_path / "good", "Codex", "C", "codex_mcp.jsonl"))
    bad = score_run(save_run(tmp_path / "bad", "Codex", "C", output=""))
    text = write_table("test", [good, bad])
    summary, runs = text.split("## Runs")
    assert "| Codex | C | 1 | 1 | 1 | 1 | 1 | 0 |" in summary
    assert "no: the agent didn't start" in runs
