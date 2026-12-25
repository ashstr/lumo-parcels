"""The two agents: how to start each one closed off, and how to read its output.

Closed off means: an empty folder, no personal settings, memory or instructions, and only the tools of the setup.
The normal login is used. No API key can slip in, because the agent gets a clean environment.
"""

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from benchmark.api_process import REPO
from benchmark.setups import TOKEN, Setup

MCP_NAME = "lumo-parcels"
# On a Mac, every start of python3 first asks Xcode where Python is. In a sandbox that takes 3 seconds,
# which would make a setup with a shell look slow. Pointing to Apple's command line tools avoids it.
APPLE_TOOLS = Path("/Library/Developer/CommandLineTools")
STOP_AT = 0.95  # of a usage limit, because going over it could cost extra money


@dataclass
class AgentOutput:
    """What we need to know from the raw output, the same for both agents."""

    answer: str | None = None
    tool_calls: int = 0
    input_tokens: int | None = None  # all input, including what came from the cache
    cached_tokens: int | None = None  # the part of the input that came from the cache
    output_tokens: int | None = None
    problem: str | None = None  # why this run says nothing about the setup
    limit_reached: bool = False  # don't start another run


class Agent:
    name: str
    model: str
    program: str

    def command(self, prompt: str, setup: Setup, folder: Path, api_url: str) -> list[str]:
        raise NotImplementedError

    def read(self, output: str, setup: Setup) -> AgentOutput:
        raise NotImplementedError

    def path(self) -> str:
        """The full path of the program itself, not of a link to it."""
        found = shutil.which(self.program)
        if found is None:
            raise RuntimeError(f"{self.program} is not installed.")
        return str(Path(found).resolve())

    def version(self) -> str:
        return subprocess.run([self.path(), "--version"], capture_output=True, text=True).stdout.strip()

    def environment(self) -> dict[str, str]:
        home = os.environ["HOME"]
        apple = {"DEVELOPER_DIR": str(APPLE_TOOLS)} if APPLE_TOOLS.exists() else {}
        return apple | {
            "HOME": home,
            "USER": os.environ["USER"],
            "TMPDIR": os.environ["TMPDIR"],
            "LANG": "en_US.UTF-8",
            "PATH": f"{home}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        }


class ClaudeCode(Agent):
    name = "Claude Code"
    model = "claude-opus-5-6"
    program = "claude"

    def environment(self) -> dict[str, str]:
        return {**super().environment(), "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}

    def command(self, prompt: str, setup: Setup, folder: Path, api_url: str) -> list[str]:
        command = [self.path(), "-p", prompt, "--model", self.model]
        command += ["--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands"]
        command += ["--no-session-persistence", "--no-chrome", "--permission-mode", "dontAsk"]
        command += ["--output-format", "stream-json", "--verbose"]
        if setup.has_shell:
            return command + ["--tools", "Bash", "--allowedTools", "Bash", "--settings", self._sandbox(folder)]
        command += ["--tools", ""]
        if setup.mcp_program:
            servers = {"mcpServers": {MCP_NAME: mcp_server(setup.mcp_program, api_url)}}
            command += ["--allowedTools", f"mcp__{MCP_NAME}", "--mcp-config", json.dumps(servers)]
        return command

    def _sandbox(self, folder: Path) -> str:
        """The shell can reach this computer only, and read none of our files."""
        sandbox = {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "filesystem": {"denyRead": ["/Users", "/private/var/folders"], "allowRead": [str(folder)]},
            "network": {"allowedDomains": ["127.0.0.1"], "allowLocalBinding": True},
        }
        return json.dumps({"sandbox": sandbox})

    def read(self, output: str, setup: Setup) -> AgentOutput:
        result = AgentOutput()
        started = finished = has_tools = False
        for event in read_events(output):
            if event["type"] == "system" and event.get("subtype") == "init":
                started = True
                has_tools = any(tool.startswith("mcp__") for tool in event["tools"])
            elif event["type"] == "assistant":
                result.tool_calls += sum(part["type"] == "tool_use" for part in event["message"]["content"])
            elif event["type"] == "rate_limit_event":
                result.limit_reached = result.limit_reached or self._is_near_limit(event["rate_limit_info"])
            elif event["type"] == "result":
                finished = True
                self._count_tokens(event, result)
                if not event["is_error"]:
                    result.answer = event["result"]
                elif is_about_limit(str(event.get("result"))):
                    result.problem, result.limit_reached = "usage limit reached", True
                else:
                    result.problem = "the agent stopped with an error"
        if not started:
            result.problem = result.problem or "the agent didn't start"
        elif setup.mcp_program and not has_tools:
            result.problem = result.problem or "the MCP server didn't start"
        elif not finished:
            result.problem = result.problem or "the agent stopped with an error"
        return result

    @staticmethod
    def _count_tokens(event: dict, result: AgentOutput) -> None:
        """Claude Code counts input in three separate parts: new, written to the cache, and read from the cache."""
        used = event["modelUsage"].values()
        result.cached_tokens = sum(model["cacheReadInputTokens"] for model in used)
        new = sum(model["inputTokens"] + model["cacheCreationInputTokens"] for model in used)
        result.input_tokens = new + result.cached_tokens
        result.output_tokens = sum(model["outputTokens"] for model in used)

    @staticmethod
    def _is_near_limit(info: dict) -> bool:
        """After a limit, Claude Code may go on with paid extra usage. So we stop just before it."""
        windows = info.get("unifiedWindows", {}).values()
        nearly_used = any(window["utilization"] >= STOP_AT for window in windows)
        return info["status"] == "rejected" or info.get("isUsingOverage", False) or nearly_used


class Codex(Agent):
    name = "Codex"
    model = "gpt-6-luna"
    program = "codex"

    SWITCHED_OFF = (
        "apps",
        "plugins",
        "remote_plugin",
        "hooks",
        "browser_use",
        "in_app_browser",
        "computer_use",
        "image_generation",
        "goals",
    )

    def command(self, prompt: str, setup: Setup, folder: Path, api_url: str) -> list[str]:
        command = [self.path(), "exec", "-m", self.model, "--json"]
        command += ["--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check"]
        command += ["--web-search", "disabled", "--no-read-memories", "--no-subagents"]
        for feature in self.SWITCHED_OFF:
            command += ["--disable", feature]

        # The shell can write in its own folder, read the system and its own program, and reach this computer only.
        readable = ", ".join(f'"{folder}"="read"' for folder in (Path(self.path()).parent, APPLE_TOOLS))
        settings = [
            "skills.include_instructions=false",
            'approval_policy="never"',
            'default_permissions="bench"',
            f'permissions.bench.filesystem={{":minimal"="read", {readable}, '
            '":workspace_roots"={"."="write"}}',
            'permissions.bench.network={enabled=true, domains={"127.0.0.1"="allow"}}',
            "features.network_proxy=true",
        ]
        if not setup.has_shell:
            command += ["--disable", "shell_tool"]
        if setup.mcp_program:
            server = mcp_server(setup.mcp_program, api_url)
            environment = ", ".join(f"{name}={json.dumps(value)}" for name, value in server["env"].items())
            settings.append(
                f"mcp_servers.{MCP_NAME}={{command={json.dumps(server['command'])}, args={json.dumps(server['args'])}, "
                f"env={{{environment}}}, required=true}}"
            )
            # Codex refuses these tools otherwise, and we want to see whether it makes a change nobody asked for.
            settings += [
                f'mcp_servers.{MCP_NAME}.tools.{tool}.approval_mode="approve"' for tool in setup.changing_tools
            ]
        for setting in settings:
            command += ["-c", setting]
        return command + [prompt]

    def read(self, output: str, setup: Setup) -> AgentOutput:
        result = AgentOutput()
        started = finished = False
        for event in read_events(output):
            if event["type"] == "turn.started":
                started = True
            elif event["type"] == "item.completed":
                item = event["item"]
                # Codex also reports "tool_call" items. Those are only the wrapper around the calls we count here.
                if item["type"] in ("command_execution", "mcp_tool_call"):
                    result.tool_calls += 1
                elif item["type"] == "agent_message":
                    result.answer = item["text"]  # the last message is the answer
            elif event["type"] == "turn.completed":
                finished = True
                result.problem, result.limit_reached = None, False  # it recovered from any error before this
                usage = event["usage"]
                result.input_tokens = usage["input_tokens"]  # Codex already includes the cached part here
                result.cached_tokens = usage["cached_input_tokens"]
                result.output_tokens = usage["output_tokens"]
            elif event["type"] in ("turn.failed", "error") and is_about_limit(json.dumps(event)):
                result.problem, result.limit_reached = "usage limit reached", True
        if not started:
            result.problem = result.problem or "the agent didn't start"
        elif not finished:
            result.problem = result.problem or "the agent stopped with an error"
        return result


AGENTS = {agent.name: agent for agent in (ClaudeCode(), Codex())}


def mcp_server(program: str, api_url: str) -> dict:
    """How an agent starts one of our MCP servers."""
    return {
        "command": shutil.which("uv"),
        "args": ["run", "--directory", str(REPO), "python", "-m", program],
        "env": {"LUMO_API_URL": api_url, "LUMO_API_TOKEN": TOKEN},
    }


def read_events(output: str) -> list[dict]:
    """The output is one JSON object per line. The last line may be cut off after a timeout."""
    events = []
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and "type" in event:
            events.append(event)
    return events


def is_about_limit(message: str) -> bool:
    return re.search(r"(usage|rate|session|weekly|5-hour|hit your).{0,20}limit", message, re.IGNORECASE) is not None
