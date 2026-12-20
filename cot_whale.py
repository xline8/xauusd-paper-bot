"""Fade-the-whale signal from CFTC COT gold positioning.

Backtest rule, exactly as tested on 2014-2023: the whale is managed
money in gold futures. Net long and rising versus four reports ago
means the whale is crowded long, so this version only takes shorts;
net short and falling means only longs; anything else, no trade.
Following the whale lost money in that test; fading it helped
donchian but stayed unproven and unstable, which is why this runs
as its own paper version instead of changing existing rules.

Positions are as of the report date and released three days later
(Friday 15:30 ET for a Tuesday report). A report is usable only
when its release date is strictly before the setup's server date,
and data older than ten days is treated as stale: no trade, never
a guessed direction.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE_PATH = ROOT / "cot_cache.json"
# CFTC disaggregated futures-only COT, gold contract.
SOCRATA_URL = (
    "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
    "?$limit=8&$order=report_date_as_yyyy_mm_dd%20DESC"
    "&$select=report_date_as_yyyy_mm_dd,"
    "m_money_positions_long_all,m_money_positions_short_all"
    "&market_and_exchange_names=GOLD%20-%20COMMODITY%20EXCHANGE%20INC.")
MAX_REPORT_AGE_DAYS = 10


def parse_reports(rows: list[dict]) -> list[dict]:
    """Newest first: report date and managed-money net position."""
    reports = [{
        "report_date": row["report_date_as_yyyy_mm_dd"][:10],
        "net": int(row["m_money_positions_long_all"])
        - int(row["m_money_positions_short_all"]),
    } for row in rows]
    return sorted(reports, key=lambda r: r["report_date"],
                  reverse=True)


def whale_state(reports: list[dict],
                server_day: date) -> dict | None:
    """Whale direction usable on a server date, or None if the
    newest usable report is stale or missing."""
    usable = [r for r in reports
              if date.fromisoformat(r["report_date"])
              + timedelta(days=3) < server_day]
    if len(usable) < 5:
        return None
    latest, four_ago = usable[0], usable[4]
    report_day = date.fromisoformat(latest["report_date"])
    if (server_day - report_day).days > MAX_REPORT_AGE_DAYS:
        return None
    change = latest["net"] - four_ago["net"]
    if latest["net"] > 0 and change > 0:
        direction = 1
    elif latest["net"] < 0 and change < 0:
        direction = -1
    else:
        direction = 0
    return {"report_date": latest["report_date"],
            "release_date": str(report_day + timedelta(days=3)),
            "net": latest["net"], "change_4w": change,
            "whale_direction": direction}


def fade_allows(setup_direction: str, whale_direction: int) -> bool:
    return (setup_direction == "SHORT" and whale_direction == 1) \
        or (setup_direction == "LONG" and whale_direction == -1)


def fetch_reports() -> list[dict]:
    request = urllib.request.Request(
        SOCRATA_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        rows = json.loads(response.read())
    return parse_reports(rows)


def load_or_refresh(today: date | None = None) -> list[dict]:
    """Cached reports, refreshed at most once a day. A failed fetch
    falls back to the cache; staleness is judged in whale_state."""
    today = today or datetime.now(timezone.utc).date()
    cache = {}
    if CACHE_PATH.exists():
        cache = json.loads(CACHE_PATH.read_text())
    if cache.get("fetched_on") == str(today) and cache.get("reports"):
        return cache["reports"]
    try:
        reports = fetch_reports()
    except Exception:
        return cache.get("reports", [])
    CACHE_PATH.write_text(json.dumps(
        {"fetched_on": str(today), "reports": reports}, indent=1))
    return reports
