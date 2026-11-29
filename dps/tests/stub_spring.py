"""A stand-in for the CTS Spring app, for tests only.

DPS asks CTS nothing (architect's flow, 29 Nov 2026): its only call is the signed result callback. The stand-in
answers that one route with 202 and records every request, so a test can prove nothing else was called.
"""

from __future__ import annotations

import json

import httpx

CALLBACK = "/api/v1/dps/callbacks"


class StubSpring:
    """Call ``client()`` for an httpx client for ``SpringClient``; ``calls`` holds (method, path, headers, body)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict, dict | None]] = []

    def client(self) -> httpx.Client:
        return httpx.Client(base_url="http://spring", transport=httpx.MockTransport(self.handle))

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, dict(request.headers), body))
        if (request.method, request.url.path) == ("POST", CALLBACK):
            return httpx.Response(202)
        return httpx.Response(404, json={"error": "CTS has no such route for DPS"})

    def asked(self) -> list[str]:
        """Every call that was not the callback (must stay empty)."""
        return [f"{m} {p}" for m, p, _, _ in self.calls if (m, p) != ("POST", CALLBACK)]
