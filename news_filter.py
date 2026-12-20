"""News-event filter for the M15-AI + Berita paper version.

High-impact US releases are volatility events, not direction events:
the first hour moves several times the normal range and stops at a
normal distance get hit by noise. This version is a clone of M15-AI
that skips entries around those releases and closes open positions
just before them. The calendar is curated in events.json from
official schedules; if coverage is about to run out, records are
flagged calendar_stale instead of pretending protection exists.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# class -> (minutes before, minutes after) entry skip window.
# Minutes of a meeting are not a decision, so they never block.
WINDOWS = {"release": (15, 60), "fomc": (15, 90)}


def load_calendar(path: Path | None = None) -> dict:
    path = path or ROOT / "events.json"
    if not path.exists():
        return {"coverage_until": None, "events": []}
    return json.loads(path.read_text())


def _event_ts(event: dict) -> int:
    return int(datetime.fromisoformat(event["time_utc"]).timestamp())


def event_window(event: dict) -> tuple[int, int] | None:
    window = WINDOWS.get(event.get("class"))
    if window is None:
        return None
    ts = _event_ts(event)
    return ts - window[0] * 60, ts + window[1] * 60


def blocking_event(calendar: dict, entry_ts: int) -> dict | None:
    for event in calendar.get("events", []):
        window = event_window(event)
        if window and window[0] <= entry_ts <= window[1]:
            return event
    return None


def next_event(calendar: dict, ts: int,
               within_hours: int = 24) -> dict | None:
    upcoming = [e for e in calendar.get("events", [])
                if ts < _event_ts(e) <= ts + within_hours * 3600
                and event_window(e) is not None]
    if not upcoming:
        return None
    return min(upcoming, key=_event_ts)


def calendar_stale(calendar: dict, ts: int) -> bool:
    coverage = calendar.get("coverage_until")
    if not coverage:
        return True
    until = int(datetime.fromisoformat(coverage).timestamp())
    return until - ts < 3 * 86400


def news_record(ai_record: dict, calendar: dict,
                entry_ts: int) -> dict | None:
    """The news version's copy of an M15-AI setup, or None if the
    entry falls inside a high-impact event window."""
    if blocking_event(calendar, entry_ts) is not None:
        return None
    family = ai_record["candidate"].rsplit("_", 1)[1]
    record = {**ai_record,
              "candidate": f"m15_news_{family}",
              "timeframe": "15m_news",
              "news_filter": "passed"}
    upcoming = next_event(calendar, entry_ts)
    if upcoming:
        record["next_event_name"] = upcoming["name"]
        record["next_event_time_utc"] = upcoming["time_utc"]
    if calendar_stale(calendar, entry_ts):
        record["calendar_stale"] = True
    return record
