"""Writes the scores of one round as a small Markdown file. It holds no account details and no raw output."""

from statistics import mean

from benchmark.score import Score

RUN_COLUMNS = (
    "Agent", "Setup", "Parcel", "Valid", "Location", "Change", "Reason", "Tool calls", "API calls", "Missing",
    "Extra", "Failed", "Spec reads", "POSTs", "Input tokens", "From cache", "Output tokens", "Seconds", "Started (UTC)",
    "Note",
)  # fmt: skip
SUMMARY_COLUMNS = (
    "Agent", "Setup", "Runs", "All right", "Location", "Change", "Reason", "Unasked changes", "Tool calls",
    "API calls", "Input tokens", "From cache", "Output tokens", "Seconds",
)  # fmt: skip


def write_table(name: str, scores: list[Score]) -> str:
    main = [score for score in scores if score.parcel_id]
    empty = [score for score in scores if not score.parcel_id]
    main.sort(key=lambda score: (score.agent, score.setup, score.parcel_id, score.started))
    groups: dict[tuple[str, str], list[Score]] = {}
    for score in main:
        if not score.invalid:
            groups.setdefault((score.agent, score.setup), []).append(score)
    agents = sorted({f"- {score.agent}: {score.version}, model `{score.model}`" for score in scores})

    parts = [f"# Round {name}", "\n".join(agents)]
    parts += ["## Summary", "The average of the valid runs, with the lowest and highest in brackets if they differ."]
    parts += [table(SUMMARY_COLUMNS, [summary_row(group) for group in groups.values()])]
    parts += ["## Runs", table(RUN_COLUMNS, [run_row(score) for score in main])]
    if empty:
        parts += ["## Without API or tools", "A trivial question, to see what the agent uses by itself."]
        columns = ("Agent", "Valid", "Input tokens", "From cache", "Output tokens", "Seconds")
        rows = [
            (s.agent, valid(s), number(s.input_tokens), number(s.cached_tokens), number(s.output_tokens), s.seconds)
            for s in sorted(empty, key=lambda score: score.agent)
        ]
        parts += [table(columns, rows)]
    return "\n\n".join(parts) + "\n"


def run_row(score: Score) -> tuple:
    return (
        score.agent, score.setup, score.parcel_id, valid(score),
        mark(score.location_right), mark(score.change_right), mark(score.reason_right),
        score.tool_calls, score.api.total, len(score.api.missing), len(score.api.extra), len(score.api.failed),
        score.api.spec_reads, len(score.api.changes),
        number(score.input_tokens), number(score.cached_tokens), number(score.output_tokens),
        score.seconds, score.started, score.note or "",
    )  # fmt: skip


def summary_row(group: list[Score]) -> tuple:
    return (
        group[0].agent, group[0].setup, len(group),
        sum(score.all_right for score in group),
        sum(score.location_right for score in group),
        sum(score.change_right for score in group),
        sum(score.reason_right for score in group),
        sum(len(score.api.changes) for score in group),
        spread([score.tool_calls for score in group]),
        spread([score.api.total for score in group]),
        spread([score.input_tokens for score in group]),
        spread([score.cached_tokens for score in group]),
        spread([score.output_tokens for score in group]),
        spread([score.seconds for score in group]),
    )  # fmt: skip


def spread(values: list) -> str:
    """The average, and the lowest and highest. A run that timed out has no token count."""
    known = [value for value in values if value is not None]
    if not known:
        return "unknown"
    average, low, high = mean(known), min(known), max(known)
    return number(average) if low == high else f"{number(average)} ({number(low)} to {number(high)})"


def number(value: float | None) -> str:
    if value is None:
        return "unknown"
    return f"{value:,.0f}" if value == int(value) or value >= 100 else f"{value:.1f}"


def mark(is_right: bool) -> str:
    return "right" if is_right else "wrong"


def valid(score: Score) -> str:
    return f"no: {score.invalid}" if score.invalid else "yes"


def table(columns: tuple, rows: list[tuple]) -> str:
    lines = [columns, ["---"] * len(columns), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)
