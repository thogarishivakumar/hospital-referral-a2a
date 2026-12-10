"""Run a referral across two hospitals over A2A, offline.

    python -m referral.demo
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import warnings

from .flow import run_referral
from .hospitals import PROFILES

RULE = "-" * 72


def _print_card(hospital: str, card: dict) -> None:
    interfaces = card.get("supportedInterfaces", [])
    bindings = ", ".join(
        f"{item.get('protocolBinding')} {item.get('protocolVersion')} at {item.get('url')}"
        for item in interfaces
    )
    skills = ", ".join(skill.get("id", "?") for skill in card.get("skills", []))
    print(f"  {PROFILES[hospital]['display_name']}")
    print(f"    card name: {card.get('name')}  version: {card.get('version')}")
    print(f"    interface: {bindings}")
    print(f"    skills: {skills}")


async def _run() -> None:
    print(RULE)
    print("Referral between two hospitals, over A2A")
    print("Model: replay (scripted, no API key). The protocol is real; the model is not.")
    print(RULE)
    print()
    print("Each hospital serves its own agent card on its own port:")
    result = await run_referral()

    for hospital, card in result["cards"].items():
        _print_card(hospital, card)
    print()
    print("Referral")
    print(RULE)
    for line in result["transcript"]:
        print(line)
    print()
    print("Holds after the run:")
    for hospital, held in result["holds"].items():
        label = PROFILES[hospital]["display_name"]
        if not held:
            print(f"  {label}: no holds")
        for slot in held:
            print(
                f"  {label}: {slot['hold_id']} {slot['date']} {slot['time']}"
                f" {slot['doctor']} for {slot['patient_ref']}"
            )
    print(RULE)


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description="Run the A2A referral demo.").parse_args(argv)
    warnings.filterwarnings("ignore")
    # The replay model reports no token counts, so ADK logs one INFO line per
    # call about the missing usage metadata. Nothing to act on.
    logging.disable(logging.INFO)
    asyncio.run(_run())


if __name__ == "__main__":
    main()
