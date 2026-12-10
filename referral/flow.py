"""The whole referral, start to finish, reusable by the demo and the tests.

Two hospital agents are served over A2A on their own ports, each with its own
database. The referring clinic's coordinator asks them one at a time and keeps
the slot it is given.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from typing import Any

from . import hospitals
from .coordinator import build_coordinator
from .partner import build_partner_agent
from .replay import Call, ReplayLlm, Say, latest
from .runtime import run_message
from .servers import RunningAgent
from .transcript import render

SPECIALTY = "Cardiology"
PATIENT_REF = "REF-1042"
DEADLINE_DAYS = 5


def default_deadline(today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    return (today + dt.timedelta(days=DEADLINE_DAYS)).isoformat()


def _describe_hold(result: dict) -> str:
    if result.get("ok"):
        return (
            f"Held {result['date']} at {result['time']} with {result['doctor']}. "
            f"Hold reference {result['hold_id']}."
        )
    earliest = result.get("earliest") or "nothing open"
    deadline = str(result.get("reason", "")).split(" on or before ")[-1]
    return f"Nothing on or before {deadline}. The earliest I have is {earliest}."


def _partner_model(deadline: str, specialty: str, patient_ref: str) -> ReplayLlm:
    hold_plan = [
        Call(
            "hold_earliest_slot",
            {"specialty": specialty, "on_or_before": deadline, "patient_ref": patient_ref},
        ),
        Say(lambda results: _describe_hold(results[-1])),
    ]
    list_plan = [
        Call("list_open_slots", {"specialty": specialty, "on_or_before": deadline}),
        Say(
            lambda results: "Open inside the window: "
            + json.dumps(results[-1].get("open", []), ensure_ascii=False)
        ),
    ]
    return ReplayLlm(
        model="replay",
        routes=[("hold", hold_plan), ("slot", list_plan)],
        default_plan=list_plan,
    )


def _coordinator_plan(deadline: str, specialty: str, patient_ref: str) -> list:
    request = (
        f"{specialty} referral for patient {patient_ref}. "
        f"Please hold the earliest {specialty.lower()} slot on or before {deadline}."
    )
    return [
        Call("sunrise_hospital", {"request": request}),
        Call("greenview_hospital", {"request": request}),
        Say(lambda results: "Referral placed. " + str(latest(results, "result"))),
    ]


async def run_referral(
    *,
    deadline: str | None = None,
    patient_ref: str = PATIENT_REF,
    specialty: str = SPECIALTY,
    workdir: str | None = None,
) -> dict[str, Any]:
    deadline = deadline or default_deadline()
    workdir = workdir or tempfile.mkdtemp(prefix="referral-")
    dbs = {
        hospital: hospitals.init_db(hospital, os.path.join(workdir, f"{hospital}.db"))
        for hospital in hospitals.PROFILES
    }

    servers: dict[str, RunningAgent] = {}
    try:
        for hospital in ("sunrise", "greenview"):
            agent = build_partner_agent(
                hospital,
                dbs[hospital],
                _partner_model(deadline, specialty, patient_ref),
            )
            servers[hospital] = RunningAgent(agent).start()

        cards = {hospital: server.card_url for hospital, server in servers.items()}
        coordinator_model = ReplayLlm(
            model="replay",
            default_plan=_coordinator_plan(deadline, specialty, patient_ref),
        )
        coordinator = build_coordinator(cards, lambda _name: coordinator_model)
        user_text = (
            f"My patient needs a {specialty.lower()} opinion before {deadline}. "
            f"Reference {patient_ref}. Find a slot and hold it."
        )
        events = await run_message(coordinator, user_text)
        return {
            "deadline": deadline,
            "user_text": user_text,
            "transcript": render(events, user_text),
            "cards": {hospital: server.card() for hospital, server in servers.items()},
            "holds": {hospital: hospitals.held_slots(path) for hospital, path in dbs.items()},
            # What the coordinator's model was offered: one tool per remote agent.
            "coordinator_tools": coordinator_model.seen_tools[0] if coordinator_model.seen_tools else [],
            "databases": dbs,
        }
    finally:
        for server in servers.values():
            server.stop()
