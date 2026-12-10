"""Booking data for two hospitals that do not share a database.

Each hospital gets its own SQLite file. Day offsets are relative to today so the
demo never runs against last month's calendar.
"""

from __future__ import annotations

import datetime as dt
import secrets
import sqlite3
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS slots (
  slot_id TEXT PRIMARY KEY,
  specialty TEXT NOT NULL,
  doctor TEXT NOT NULL,
  date TEXT NOT NULL,
  time TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  patient_ref TEXT,
  hold_id TEXT
);
"""

# day_offset is days from today. Sunrise has nothing inside a five day window;
# Greenview does, which is what makes the referral interesting.
PROFILES: dict[str, dict[str, Any]] = {
    "sunrise": {
        "display_name": "Sunrise Speciality, Jubilee Hills",
        "slots": [
            ("Cardiology", "Dr. Rao", 6, "09:30"),
            ("Cardiology", "Dr. Rao", 6, "11:00"),
            ("Cardiology", "Dr. Rao", 8, "09:30"),
        ],
    },
    "greenview": {
        "display_name": "Greenview Multispeciality, Whitefield",
        "slots": [
            ("Cardiology", "Dr. Menon", 4, "15:30"),
            ("Cardiology", "Dr. Menon", 9, "10:00"),
        ],
    },
}


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(hospital: str, db_path: str, today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    profile = PROFILES[hospital]
    conn = connect(db_path)
    try:
        with conn:
            conn.executescript(SCHEMA)
            if conn.execute("SELECT COUNT(*) FROM slots").fetchone()[0] == 0:
                rows = []
                for specialty, doctor, offset, time in profile["slots"]:
                    date = (today + dt.timedelta(days=offset)).isoformat()
                    rows.append(
                        (
                            f"{hospital}-{specialty.lower()}-{date}T{time}",
                            specialty,
                            doctor,
                            date,
                            time,
                        )
                    )
                conn.executemany(
                    "INSERT INTO slots (slot_id, specialty, doctor, date, time)"
                    " VALUES (?,?,?,?,?)",
                    rows,
                )
    finally:
        conn.close()
    return db_path


def open_slots(
    db_path: str, specialty: str, on_or_before: str | None = None
) -> list[dict[str, Any]]:
    sql = (
        "SELECT slot_id, specialty, doctor, date, time FROM slots"
        " WHERE status='open' AND lower(specialty)=lower(?)"
    )
    args: list[Any] = [specialty]
    if on_or_before:
        sql += " AND date<=?"
        args.append(on_or_before)
    sql += " ORDER BY date, time"
    conn = connect(db_path)
    try:
        return [dict(row) for row in conn.execute(sql, args)]
    finally:
        conn.close()


def earliest_date(db_path: str, specialty: str) -> str | None:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT MIN(date) FROM slots WHERE status='open' AND lower(specialty)=lower(?)",
            (specialty,),
        ).fetchone()
    finally:
        conn.close()
    return row[0] if row and row[0] else None


def hold_earliest(
    db_path: str, specialty: str, on_or_before: str, patient_ref: str
) -> dict[str, Any]:
    """Hold the earliest open slot inside the window, or say what the earliest is."""
    slots = open_slots(db_path, specialty, on_or_before)
    if not slots:
        return {
            "ok": False,
            "reason": f"no {specialty} slot on or before {on_or_before}",
            "earliest": earliest_date(db_path, specialty),
        }
    target = slots[0]
    hold_id = "HLD-" + secrets.token_hex(2).upper()
    conn = connect(db_path)
    try:
        with conn:
            # Conditional update: two callers cannot hold the same slot.
            cursor = conn.execute(
                "UPDATE slots SET status='held', patient_ref=?, hold_id=?"
                " WHERE slot_id=? AND status='open'",
                (patient_ref, hold_id, target["slot_id"]),
            )
        if cursor.rowcount != 1:
            return {"ok": False, "reason": "slot was taken while holding"}
    finally:
        conn.close()
    return {
        "ok": True,
        "hold_id": hold_id,
        "specialty": target["specialty"],
        "doctor": target["doctor"],
        "date": target["date"],
        "time": target["time"],
        "patient_ref": patient_ref,
    }


def held_slots(db_path: str) -> list[dict[str, Any]]:
    conn = connect(db_path)
    try:
        return [
            dict(row)
            for row in conn.execute(
                "SELECT hold_id, specialty, doctor, date, time, patient_ref FROM slots"
                " WHERE status='held' ORDER BY date, time"
            )
        ]
    finally:
        conn.close()
