"""Explain why each losing paper trade lost, once a week.

Runs after settle.py at the end of the market week (the
Saturday 04:05 WIB report, covering Monday to Friday server
days). Every loss of that week gets one
plain-language cause from the candle path: wrong direction,
fighting the day's move, a stop that was hit before price later
reached the target, a near-target reversal, or a stop-out caused
by the minimum lot being too large for the balance. Reviews are
appended to loss_reviews.jsonl so recurring causes accumulate.

Strategies are not changed on one day's losses. A cause earns a
separate improved paper version only after it repeats in at
least 10 unique losing events, at least 40% of all unique losing
events, with at least 20 unique losing events recorded. The old
version keeps running as the comparison.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from messages import render_loss_midweek, render_loss_reviews
from settle import normalize_trades

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")
PIP_SIZE = 0.10
UPDATE_MIN_EVENTS = 20
UPDATE_MIN_CAUSE = 10
UPDATE_MIN_SHARE = 0.40

def _day_bounds(server_day: str) -> tuple[int, int]:
    start = datetime.fromisoformat(server_day + "T00:00") \
        .replace(tzinfo=SERVER_TZ)
    end = datetime.fromisoformat(server_day + "T23:00") \
        .replace(tzinfo=SERVER_TZ)
    return int(start.timestamp()), int(end.timestamp())


def review_loss(outcome: dict, trade: dict | None,
                candles: list[dict]) -> dict:
    """One loss, classified from the candles after its entry."""
    direction = 1 if outcome["direction"] == "LONG" else -1
    entry = float(outcome["entry"])
    risk = abs(entry - float(outcome["stop_loss"]))
    target = float(trade["take_profit"]) if trade else \
        entry + direction * 1.5 * risk
    day_start, day_end = _day_bounds(outcome["server_day"])
    day_candles = sorted(
        (c for c in candles if day_start <= c["time"] < day_end),
        key=lambda c: c["time"])
    day_move = ((day_candles[-1]["close"] - day_candles[0]["open"])
                / PIP_SIZE) if day_candles else 0.0

    start = outcome["entry_time"] // 900 * 900
    path = [c for c in day_candles if c["time"] >= start]
    exit_price = float(outcome["exit"])
    exit_index = len(path) - 1
    if outcome["exit_reason"] in ("stop_loss", "stop_out"):
        for index, candle in enumerate(path):
            touched = (candle["low"] <= exit_price if direction == 1
                       else candle["high"] >= exit_price)
            if touched:
                exit_index = index
                break
    before_exit = path[:exit_index] \
        if outcome["exit_reason"] in ("stop_loss", "stop_out") \
        else path
    favorable = [direction * ((c["high"] if direction == 1
                               else c["low"]) - entry)
                 for c in before_exit]
    mfe_pips = max([0.0] + favorable) / PIP_SIZE
    after_exit = path[exit_index + 1:]
    tp_after = any(
        c["high"] >= target if direction == 1
        else c["low"] <= target for c in after_exit)
    minutes = 0
    if path and 0 <= exit_index < len(path):
        minutes = max(0, (path[exit_index]["time"] + 900
                          - outcome["entry_time"]) // 60)

    mfe_r = mfe_pips * PIP_SIZE / risk if risk else 0.0
    target_pips = abs(target - entry) / PIP_SIZE
    against_day = direction * day_move <= -50
    reason = outcome["exit_reason"]
    if reason == "stop_out":
        category = "stop_out"
    elif reason == "news_event_exit":
        category = "news_exit"
    elif reason == "market_close":
        category = "no_follow_through"
    elif tp_after:
        category = "false_stop"
    elif mfe_pips >= 0.8 * target_pips:
        category = "near_tp_reversal"
    elif mfe_r >= 0.5:
        category = "gave_back"
    elif mfe_r < 0.2 and against_day:
        category = "wrong_direction_against_day"
    elif mfe_r < 0.2:
        category = "wrong_direction"
    else:
        category = "reversal"

    return {
        "key": outcome["key"],
        "candidate": outcome["candidate"],
        "version": outcome.get("version"),
        "server_day": outcome["server_day"],
        "direction": outcome["direction"],
        "entry": entry,
        "exit": exit_price,
        "exit_reason": reason,
        "entry_time": outcome["entry_time"],
        "pnl_usd": outcome.get("pnl_usd"),
        "category": category,
        "mfe_pips": round(mfe_pips),
        "target_pips": round(target_pips),
        "minutes_to_exit": int(minutes),
        "tp_after_exit": tp_after,
        "day_move_pips": round(day_move),
    }


def _event_key(review: dict) -> tuple:
    # Several versions often take the same entry in the same
    # quarter hour. That is one market move, not several proofs.
    return (review["server_day"], review["entry_time"] // 900,
            review["direction"], round(review["entry"], 1))


def format_reviews(week: list[dict], history: list[dict]) -> str:
    events = {_event_key(r) for r in history}
    causes = Counter()
    seen = set()
    for review in history:
        marker = (_event_key(review), review["category"])
        if marker not in seen:
            seen.add(marker)
            causes[review["category"]] += 1
    top, top_count = (causes.most_common(1)[0] if events
                      else (None, 0))
    threshold_met = bool(
        events and len(events) >= UPDATE_MIN_EVENTS
        and top_count >= UPDATE_MIN_CAUSE
        and top_count / len(events) >= UPDATE_MIN_SHARE)
    return render_loss_reviews(week, len(events), top, top_count,
                               threshold_met)


def week_window(close_day: date) -> tuple[str, str]:
    """Monday and Friday of the last completed market week.

    The Saturday report settles Friday, so close_day is that
    Friday. A midweek run points at the previous completed
    week instead of reviewing a half-finished one.
    """
    if close_day.weekday() >= 4:
        friday = close_day - timedelta(days=close_day.weekday() - 4)
    else:
        friday = close_day - timedelta(days=close_day.weekday() + 3)
    monday = friday - timedelta(days=4)
    return str(monday), str(friday)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip()]


def main() -> int:
    server_now = datetime.now(timezone.utc).astimezone(SERVER_TZ)
    close_day = server_now.date()
    if server_now.hour < 23:
        close_day -= timedelta(days=1)
    monday, friday = week_window(close_day)

    outcomes = _read_jsonl(ROOT / "outcomes.jsonl")
    losses = [o for o in outcomes
              if monday <= o["server_day"] <= friday
              and (o.get("pnl_usd") or 0) < 0]
    history = _read_jsonl(ROOT / "loss_reviews.jsonl")
    known = {r["key"] for r in history}
    missing = [o for o in losses if o["key"] not in known]
    if close_day.weekday() < 4 and not missing:
        print(render_loss_midweek())
        return 0
    if missing:
        from bot import fetch
        candles = fetch("15", 1000)
        trades = {t["key"]: t for t in normalize_trades(
            _read_jsonl(ROOT / "setups.jsonl"))}
        new = [review_loss(o, trades.get(o["key"]), candles)
               for o in missing]
        with open(ROOT / "loss_reviews.jsonl", "a") as handle:
            for review in new:
                handle.write(json.dumps(review) + "\n")
        history += new
    week = [r for r in history
            if monday <= r["server_day"] <= friday]
    week.sort(key=lambda r: (r["entry_time"], r["candidate"]))
    print(format_reviews(week, history))
    return 0

if __name__ == "__main__":
    sys.exit(main())
