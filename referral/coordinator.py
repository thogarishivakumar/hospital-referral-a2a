"""The referring clinic's agent. It owns no slots; it asks hospitals over A2A.

Each partner is a RemoteA2aAgent wrapped in an AgentTool, so the coordinator can
ask one hospital, read the answer, and decide whether to ask the next. A
transfer would hand control away; here the coordinator has to stay in the loop
to compare two hospitals.
"""

from __future__ import annotations

from typing import Callable, Union

from google.adk.a2a.agent import RemoteA2aAgent
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.tools.agent_tool import AgentTool

from . import hospitals

COORDINATOR_INSTRUCTION = """You are the referral desk of a clinic that has no cardiology
capacity of its own. You have one tool per partner hospital, and each tool sends
your request to that hospital's own agent over A2A.

- Ask one hospital at a time, in the order your tools are listed.
- In every request give the specialty, the latest acceptable date as YYYY-MM-DD,
  and the patient reference.
- If a hospital has nothing inside that date, ask the next one.
- When a hospital holds a slot, stop asking and report: hospital, doctor, date,
  time and the hold reference it gave you.
- Never invent a slot, a date or a hold reference. If no hospital can hold one,
  say that plainly.
"""


def build_coordinator(
    cards: dict[str, str],
    model_factory: Callable[[str], Union[str, BaseLlm]],
) -> LlmAgent:
    tools = []
    for hospital in cards:
        display = hospitals.PROFILES[hospital]["display_name"]
        tools.append(
            AgentTool(
                agent=RemoteA2aAgent(
                    name=f"{hospital}_hospital",
                    agent_card=cards[hospital],
                    description=f"{display}: ask about slots and hold one for a patient.",
                )
            )
        )
    return LlmAgent(
        name="referral_coordinator",
        model=model_factory("referral_coordinator"),
        description="Referring clinic's desk. Finds a specialist slot at a partner hospital.",
        instruction=COORDINATOR_INSTRUCTION,
        tools=tools,
    )
