"""API-off mode (owner 12-04: "we are out of Claude API credits ... ok if quality degrades a bit, but
pages should load").

When the Anthropic API is unusable (no credits, no key, or SNOWCAM_API=off), the pipeline keeps the
feed alive on the free student model: it reads every daylight trail, summit and base frame and stores
the fields it is sure of; stake reads, checks and new-cam profiles pause; publish states hold. The
first billing error in a pass switches the mode on for PROBE_EVERY_H hours, after which one pass tries
the API again, so the pipeline returns to normal by itself once credits are topped up.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

PROBE_EVERY_H = 6
SCHEMA = "create table if not exists api_state (key text primary key, value text);"
_BILLING = ("credit balance", "billing", "insufficient_quota", "payment required", "purchase credits")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_billing_error(e: BaseException) -> bool:
    m = f"{type(e).__name__}: {e}".lower()
    return any(k in m for k in _BILLING)


def off(con) -> tuple[bool, str]:
    """(api is off, why)."""
    if os.environ.get("SNOWCAM_API", "").lower() == "off":
        return True, "SNOWCAM_API=off"
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return True, "no ANTHROPIC_API_KEY"
    con.execute(SCHEMA)
    row = con.execute("select value from api_state where key='off_until'").fetchone()
    if row and row[0] > _now().isoformat():
        why = con.execute("select value from api_state where key='why'").fetchone()
        return True, f"{why[0] if why else 'API unusable'} (next try after {row[0][:16]}Z)"
    return False, ""


def mark_off(con, why: str) -> None:
    con.execute(SCHEMA)
    until = (_now() + timedelta(hours=PROBE_EVERY_H)).isoformat()
    con.executemany("insert or replace into api_state values (?,?)", [("off_until", until), ("why", why[:200])])
    con.commit()
    print(f"API OFF until {until[:16]}Z: {why[:200]} -> the student reads, checks and stake reads pause")


def mark_on(con) -> None:
    con.execute(SCHEMA)
    if con.execute("select 1 from api_state where key='off_until'").fetchone():
        con.execute("delete from api_state where key in ('off_until','why')")
        con.commit()
        print("API back on")
