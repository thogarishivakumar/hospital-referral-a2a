"""One hospital's agent: answers availability questions about its own slots.

The tools here are plain Python functions, not MCP. That is on purpose: in this
repo the boundary that has to be real is the one between two organisations, not
the one between an agent and its tools. The other repo does the MCP version.
"""

from __future__ import annotations

from google.adk.agents import LlmAgent

from . import hospitals


def build_partner_agent(hospital: str, db_path: str, model) -> LlmAgent:
    profile = hospitals.PROFILES[hospital]
    display_name = profile["display_name"]

    def list_open_slots(specialty: str, on_or_before: str = "") -> dict:
        """List this hospital's open slots for a specialty.

        Args:
            specialty: Specialty name, e.g. "Cardiology".
            on_or_before: Latest acceptable date as YYYY-MM-DD. Empty means any date.
        """
        slots = hospitals.open_slots(db_path, specialty, on_or_before or None)
        return {"hospital": display_name, "specialty": specialty, "open": slots}

    def hold_earliest_slot(specialty: str, on_or_before: str, patient_ref: str) -> dict:
        """Hold the earliest open slot inside a date window for a referring patient.

        Args:
            specialty: Specialty name, e.g. "Cardiology".
            on_or_before: Latest acceptable date as YYYY-MM-DD.
            patient_ref: The referring hospital's patient reference.
        """
        result = hospitals.hold_earliest(db_path, specialty, on_or_before, patient_ref)
        result["hospital"] = display_name
        return result

    return LlmAgent(
        name=f"{hospital}_hospital",
        model=model,
        description=f"{display_name}: answers availability questions and holds slots.",
        instruction=(
            f"You are the referral desk of {display_name}. You answer only for this "
            "hospital and you have no information about any other hospital.\n"
            "Use list_open_slots to see what is free and hold_earliest_slot to hold a "
            "slot for a referring patient.\n"
            "Quote the exact date, time, doctor and hold reference that the tool "
            "returned. If the tool says there is nothing inside the window, say so and "
            "give the earliest date you do have. Never invent a slot, a date or a hold "
            "reference, and never promise a slot you have not held."
        ),
        tools=[list_open_slots, hold_earliest_slot],
    )
