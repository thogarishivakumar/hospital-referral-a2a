"""Talk to a hospital agent with a plain A2A client, not with ADK."""

import pytest
from a2a.client import ClientConfig, create_client
from a2a.types import Message, Part, Role, SendMessageRequest

from referral import hospitals
from referral.partner import build_partner_agent
from referral.replay import Call, ReplayLlm, Say
from referral.servers import RunningAgent
from tests.conftest import run


async def _ask(port: int, text: str) -> list[str]:
    client = await create_client(
        f"http://127.0.0.1:{port}", ClientConfig(streaming=False)
    )
    message = Message(
        role=Role.ROLE_USER, message_id="msg-1", parts=[Part(text=text)]
    )
    texts: list[str] = []
    async for item in client.send_message(SendMessageRequest(message=message)):
        # Each item is a StreamResponse carrying a task; the answer is in the
        # task's artifacts.
        task = getattr(item, "task", None) or (item[0] if isinstance(item, tuple) else item)
        for artifact in getattr(task, "artifacts", []) or []:
            for part in artifact.parts or []:
                if getattr(part, "text", ""):
                    texts.append(part.text)
    return texts


def test_plain_a2a_client_gets_an_answer(tmp_path):
    db = hospitals.init_db("greenview", str(tmp_path / "greenview.db"))
    plan = [
        Call("list_open_slots", {"specialty": "Cardiology"}),
        Say("Two cardiology slots are open."),
    ]
    agent = build_partner_agent(
        "greenview", db, ReplayLlm(model="replay", default_plan=plan)
    )
    server = RunningAgent(agent).start()
    try:
        texts = run(_ask(server.port, "Any cardiology slots?"))
    finally:
        server.stop()
    assert texts == ["Two cardiology slots are open."]
