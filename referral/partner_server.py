"""Serve one hospital's agent over A2A as its own process.

    python -m referral.partner_server --hospital sunrise --port 8001

The agent card lands at http://127.0.0.1:8001/.well-known/agent-card.json.
"""

from __future__ import annotations

import argparse
import os
import tempfile

import uvicorn

from . import hospitals
from .partner import build_partner_agent
from .servers import CARD_PATH


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Serve a partner hospital agent over A2A.")
    parser.add_argument("--hospital", choices=sorted(hospitals.PROFILES), default="sunrise")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--db",
        default="",
        help="SQLite file for this hospital (default: a file in a temp directory)",
    )
    parser.add_argument(
        "--model", default=os.environ.get("REFERRAL_MODEL", "gemini-2.5-flash")
    )
    args = parser.parse_args(argv)

    db_path = args.db or os.path.join(
        tempfile.mkdtemp(prefix=f"{args.hospital}-"), f"{args.hospital}.db"
    )
    hospitals.init_db(args.hospital, db_path)
    agent = build_partner_agent(args.hospital, db_path, args.model)

    from google.adk.a2a.utils.agent_to_a2a import to_a2a

    app = to_a2a(agent, host=args.host, port=args.port)
    print(f"{agent.name} listening on http://{args.host}:{args.port}{CARD_PATH}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
