"""Asks both agents the same question in every setup, one run at a time and in a random order.

See README.md for how to use it.
"""

import argparse
import json
import os
import random
import signal
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from benchmark.agents import AGENTS
from benchmark.api_process import ApiProcess
from benchmark.scenarios import SCENARIOS
from benchmark.score import Score, score_run
from benchmark.setups import EMPTY, SETUPS
from benchmark.table import write_table

TIME_LIMIT = 180  # seconds
TABLES = Path(__file__).parent / "results"


@dataclass(frozen=True)
class Run:
    """One agent, one setup and one parcel."""

    agent: str
    setup: str
    parcel_id: str | None  # None: the trivial question, without API or tools

    @property
    def name(self) -> str:
        return "-".join([self.agent.replace(" ", ""), self.setup, self.parcel_id or "question"])

    def start(self, folder: Path) -> None:
        """Do the run and save everything in this new folder. Scoring comes later, from these files."""
        folder.mkdir()  # fails if it exists, so nothing is ever overwritten
        agent = AGENTS[self.agent]
        setup = SETUPS.get(self.setup, EMPTY)
        with (
            ApiProcess(folder / "requests.jsonl", setup.with_options) as api,
            tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as empty_folder,
        ):
            agent_folder = Path(empty_folder).resolve()
            prompt = setup.prompt(self.parcel_id, api.url)
            command = agent.command(prompt, setup, agent_folder, api.url)
            version = agent.version()
            started = datetime.now(UTC).isoformat(timespec="seconds")
            begin = time.monotonic()
            with (folder / "output.jsonl").open("w") as output, (folder / "errors.txt").open("w") as errors:
                exit_code = run_with_time_limit(command, agent_folder, agent.environment(), output, errors)
            seconds = round(time.monotonic() - begin, 1)

        details = {
            **asdict(self),
            "version": version,
            "model": agent.model,
            "started": started,
            "seconds": seconds,
            "timed_out": exit_code is None,
            "exit_code": exit_code,
            "prompt": prompt,
            "command": command,
        }
        (folder / "run.json").write_text(json.dumps(details, indent=2))


def run_with_time_limit(command: list[str], folder: Path, environment: dict, output, errors) -> int | None:
    """The exit code, or None if the agent was too slow and we stopped it."""
    process = subprocess.Popen(
        command,
        cwd=folder,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=errors,
        start_new_session=True,  # so that we can stop everything the agent started
    )
    try:
        return process.wait(timeout=TIME_LIMIT)
    except subprocess.TimeoutExpired:
        return None
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


class Round:
    """All runs of one round, in one folder. The order is chosen once and saved."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.runs = [Run(**run) for run in json.loads((folder / "order.json").read_text())]

    @classmethod
    def create(cls, results: Path, parcel_ids: list[str], with_empty: bool) -> "Round":
        runs = [Run(agent, setup, parcel) for agent in AGENTS for setup in SETUPS for parcel in parcel_ids]
        if with_empty:
            runs += [Run(agent, EMPTY.name, None) for agent in AGENTS]
        random.shuffle(runs)
        folder = results / datetime.now().strftime("%Y-%m-%d-%H%M%S")
        folder.mkdir(parents=True)
        (folder / "order.json").write_text(json.dumps([asdict(run) for run in runs], indent=2))
        return cls(folder)

    def go(self) -> None:
        """Do the runs that have no valid result yet, and stop at a usage limit."""
        to_do = [run for run in self.runs if not self._is_done(run)]
        for number, run in enumerate(to_do, start=1):
            folder = self._new_folder(run)
            run.start(folder)
            score = score_run(folder)
            self._save_table()
            print(f"{number}/{len(to_do)} {run.name}: {describe(score)}", flush=True)
            if score.limit_reached:
                print(f"Stopped: {run.agent} is at or near its usage limit. Later: --continue {self.folder}")
                return
        print(f"Raw output: {self.folder}\nTable: {self._table()}")

    def _folders(self, run: Run) -> list[Path]:
        return [folder for folder in self.folder.glob(f"{run.name}-try*") if (folder / "run.json").exists()]

    def _is_done(self, run: Run) -> bool:
        return any(score_run(folder).invalid is None for folder in self._folders(run))

    def _new_folder(self, run: Run) -> Path:
        tries = len(list(self.folder.glob(f"{run.name}-try*")))
        return self.folder / f"{run.name}-try{tries + 1}"

    def _table(self) -> Path:
        return TABLES / f"{self.folder.name}.md"

    def _save_table(self) -> None:
        scores = [score_run(folder) for run in self.runs for folder in self._folders(run)]
        TABLES.mkdir(exist_ok=True)
        self._table().write_text(write_table(self.folder.name, scores))


def describe(score: Score) -> str:
    if score.invalid:
        return f"invalid, {score.invalid}"
    result = "" if score.parcel_id is None else ("right, " if score.all_right else "WRONG, ")
    return f"{result}{score.seconds} s"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask both agents the same question in every setup.")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--results", type=Path, help="start a new round, with its raw output in a new folder in here")
    where.add_argument("--continue", type=Path, dest="round", help="do the missing runs of this round")
    parser.add_argument("--parcels", nargs="+", choices=SCENARIOS, default=list(SCENARIOS), help="default: all four")
    parser.add_argument("--with-empty", action="store_true", help="also one trivial question without API or tools")
    choices = parser.parse_args()
    if choices.round:
        Round(choices.round.resolve()).go()
    else:
        Round.create(choices.results.resolve(), choices.parcels, choices.with_empty).go()


if __name__ == "__main__":
    main()
