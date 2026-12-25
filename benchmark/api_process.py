"""The API in its own process, on a free port, with fresh data and its own request log."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).parent.parent


class ApiProcess:
    """Use it with `with`: the API runs inside the block and stops after it."""

    def __init__(self, request_log: Path, with_options: bool):
        self.port = self._find_free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.environment = {
            **os.environ,
            "LUMO_REQUEST_LOG": str(request_log),
            "LUMO_ADDRESS_CHANGE_OPTIONS": "on" if with_options else "off",
        }

    def __enter__(self) -> "ApiProcess":
        command = [sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(self.port), "--log-level", "warning"]
        self.process = subprocess.Popen(command, cwd=REPO, env=self.environment)
        self._wait_until_ready()
        return self

    def __exit__(self, *error: object) -> None:
        self.process.terminate()
        self.process.wait()

    def _wait_until_ready(self) -> None:
        for _ in range(100):
            if self.process.poll() is not None:
                break
            try:
                # Only connect, without a request, so that nothing lands in the request log.
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            except OSError:
                time.sleep(0.1)
        self.process.kill()
        raise RuntimeError("The API didn't start.")

    @staticmethod
    def _find_free_port() -> int:
        while True:
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                port = free.getsockname()[1]
            if port != 8000:  # other programs on the computer often use this one
                return port
