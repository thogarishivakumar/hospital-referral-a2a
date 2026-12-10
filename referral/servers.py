"""Start a partner hospital's A2A server, wait for its agent card, stop it again.

Used by the demo and the tests so neither has to shell out to uvicorn.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.request

import uvicorn
from google.adk.a2a.utils.agent_to_a2a import to_a2a

CARD_PATH = "/.well-known/agent-card.json"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class RunningAgent:
    """One agent, served over A2A on 127.0.0.1, in a background thread."""

    def __init__(self, agent, port: int | None = None):
        self.agent = agent
        self.port = port or free_port()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def card_url(self) -> str:
        # RemoteA2aAgent takes the full card URL; a2a.client.create_client takes
        # the base URL and appends the well-known path itself.
        return f"{self.base_url}{CARD_PATH}"

    def start(self, timeout: float = 20.0) -> "RunningAgent":
        # The card must advertise the same origin it is fetched from, so the host
        # passed to to_a2a is 127.0.0.1, not localhost.
        app = to_a2a(self.agent, host="127.0.0.1", port=self.port)
        self._server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        )
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                self.card()
                return self
            except Exception:
                time.sleep(0.1)
        raise RuntimeError(f"{self.agent.name} did not serve a card at {self.card_url}")

    def card(self) -> dict:
        with urllib.request.urlopen(self.card_url, timeout=2) as response:
            return json.load(response)

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=10)
