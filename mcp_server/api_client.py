"""The way to the Lumo Parcels REST API. Everything goes over HTTP, like any other client."""

from typing import Any
from urllib.parse import quote

import httpx2
from mcp.server.mcpserver.exceptions import ToolError


class LumoApi:
    def __init__(self, http: httpx2.Client):
        """`http` already knows the API's address and the customer's token."""
        self.http = http

    @classmethod
    def connect(cls, url: str, token: str) -> "LumoApi":
        return cls(httpx2.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}))

    def get(self, *path: str, **query: str) -> Any:
        """get("parcels", "LP-1006", "events") calls GET /parcels/LP-1006/events."""
        return self._send("GET", path, params=query)

    def post(self, *path: str, body: dict) -> Any:
        return self._send("POST", path, json=body)

    def _send(self, method: str, path: tuple[str, ...], **content: Any) -> Any:
        url = "/" + "/".join(quote(part, safe="") for part in path)
        try:
            response = self.http.request(method, url, **content)
        except httpx2.TransportError as error:
            raise ToolError("The Lumo Parcels API can't be reached.") from error
        if response.is_error:
            raise ToolError(response.text)  # the API's own code and message, unchanged
        return response.json()
