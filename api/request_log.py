"""One JSON line per request. Start each benchmark run with its own LUMO_REQUEST_LOG file."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Request


async def log_request(request: Request, call_next):
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "method": request.method,
            "path": request.url.path,  # without the query string
            "caller": getattr(request.state, "caller", None),  # customer ID, never the token
            "status": status,
        }
        log_file = Path(os.environ.get("LUMO_REQUEST_LOG", "logs/requests.jsonl"))
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a") as log:
            log.write(json.dumps(entry) + "\n")
