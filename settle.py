"""Settle paper trades at market close and print win/loss statistics.

Reads every setup the bots recorded in setups.jsonl, works out how
each paper trade would have ended (take profit, stop loss, or the
23:00 broker-server close, whichever came first), and appends the
result to outcomes.jsonl. A candle that touches both stop loss and
take profit counts as a stop loss, matching the backtest engine.
Results are in R (1R = entry-to-stop distance) after the same cost
assumption as the backtest: 0.40 price units per round trip.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import fetch
from sizing import (RISK_FRACTION, START_EQUITY, VERSIONS,
                    equivalent_lot, format_lot, format_money,
                    version_of)

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")
COST_PRICE = 0.40
# Paper portfolio the owner asked to watch: start at 10 USD, aim for
# 10,000 USD, risking 20% of the current balance per setup,
# as the owner chose on 2026-12-21.
# One pip here means a 0.10 USD move in the gold price.
TARGET_EQUITY = 10_000.0
PIP_SIZE = 0.10


def _direction(text: str) -> int:
    return 1 if text == "LONG" else -1


def normalize_trades(records: list[dict]) -> list[dict]:
    """Turn the bots' setup records into one trade per candidate."""
    trades, seen = [], set()

    def add(trade):
        if trade["key"] not in seen:
            seen.add(trade["key"])
            trades.append(trade)

    for record in records:
        if "candidate" in record:  # hourly or lower-timeframe record
            evaluated = datetime.fromisoformat(record["evaluated_at"])
            entry_time = int(evaluated.timestamp())
            candle_time = record.get("decision_candle_time",
                                     entry_time // 3600 * 3600)
            add({
                "key": f"{record['candidate']}:{candle_time}",
                "candidate": record["candidate"],
                "direction": _direction(record["direction"]),
                "entry": float(record["entry_reference"]),
                "stop_loss": float(record["stop_loss"]),
                "take_profit": float(record["take_profit"]),
                "entry_time": entry_time,
                "server_day": str(evaluated.astimezone(SERVER_TZ).date()),
            })
            continue
        day = record.get("decision_day_server")
        if not day:
            continue
        evaluated = record.get("evaluated_at")
        if evaluated and str(datetime.fromisoformat(evaluated)
                             .astimezone(SERVER_TZ).date()) > day:
            continue  # evaluated after that day ended, not a real setup
        entry_time = int(record["decision_candle"]["time"]) + 3600
        if record.get("status") == "setup":
            low, high = record["entry_zone"]
            for rule in record["rules_fired"]:
                add({
                    "key": f"{rule}:{day}",
                    "candidate": rule,
                    "direction": _direction(record["direction"]),
                    "entry": (low + high) / 2,
                    "stop_loss": float(record["stop_loss"]),
                    "take_profit": float(record["take_profit"]),
                    "entry_time": entry_time,
                    "server_day": day,
                })
        daily = record.get("daily_always")
        if daily:
            add({
                "key": f"{daily['candidate']}:{day}",
                "candidate": daily["candidate"],
                "direction": _direction(daily["direction"]),
                "entry": float(daily["entry"]),
                "stop_loss": float(daily["stop_loss"]),
                "take_profit": float(daily["take_profit"]),
                "entry_time": entry_time,
                "server_day": day,
            })
    return trades


def settle_trade(trade: dict, candles: list[dict],
                 now_ts: int, events: dict | None = None,
                 ) -> dict | None:
    """Outcome of one trade, or None while it cannot be judged yet."""
    day_end = int(datetime.fromisoformat(trade["server_day"] + "T23:00")
                  .replace(tzinfo=SERVER_TZ).timestamp())
    if now_ts < day_end:
        return None
    start = trade["entry_time"] // 900 * 900
    relevant = sorted(
        (c for c in candles if start <= c["time"] < day_end),
        key=lambda c: c["time"])
    if not relevant:
        return None

    # News-filter version only: an open position is closed at the
    # last candle close before a high-impact event window starts.
    news_cutoff = None
    if events and trade["candidate"].startswith("m15_news_"):
        from news_filter import event_window
        for event in events.get("events", []):
            window = event_window(event)
            if window and trade["entry_time"] < window[0] < day_end:
                news_cutoff = window[0]
                break
    judged = [c for c in relevant
              if news_cutoff is None or c["time"] < news_cutoff]

    direction = trade["direction"]
    exit_price = exit_reason = None
    for candle in judged:
        hit_stop = (candle["low"] <= trade["stop_loss"] if direction == 1
                    else candle["high"] >= trade["stop_loss"])
        hit_target = (candle["high"] >= trade["take_profit"]
                      if direction == 1
                      else candle["low"] <= trade["take_profit"])
        if hit_stop:
            exit_price, exit_reason = trade["stop_loss"], "stop_loss"
            break
        if hit_target:
            exit_price, exit_reason = trade["take_profit"], "take_profit"
            break
    if exit_price is None and news_cutoff is not None and judged:
        exit_price = judged[-1]["close"]
        exit_reason = "news_event_exit"
    if exit_price is None:
        covers_close = relevant[-1]["time"] >= day_end - 3600
        stale = now_ts > day_end + 3 * 86400
        if not covers_close and not stale:
            return None
        exit_price, exit_reason = relevant[-1]["close"], "market_close"

    risk = abs(trade["entry"] - trade["stop_loss"])
    result_r = direction * (exit_price - trade["entry"]) / risk \
        - COST_PRICE / risk
    return {
        "key": trade["key"],
        "candidate": trade["candidate"],
        "version": version_of(trade["candidate"]),
        "server_day": trade["server_day"],
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry": trade["entry"],
        "stop_loss": trade["stop_loss"],
        "exit": exit_price,
        "exit_reason": exit_reason,
        "entry_time": trade["entry_time"],
        "r": round(result_r, 4),
        "settled_at": datetime.fromtimestamp(
            now_ts, timezone.utc).isoformat(),
    }


def pips(outcome: dict) -> float:
    direction = 1 if outcome["direction"] == "LONG" else -1
    return direction * (outcome["exit"] - outcome["entry"]) / PIP_SIZE


def portfolio(outcomes: list[dict],
              before_day: str | None = None) -> tuple[float, float]:
    """Balance after compounding every trade, and at a day's start.

    Each trade risks RISK_FRACTION of the balance at that moment, so
    a result of r adds r times that risk amount. Trades settle in
    entry order. With before_day, also returns the balance at the
    start of that day.
    """
    equity = START_EQUITY
    start_of_day = START_EQUITY
    ordered = sorted(outcomes, key=lambda o: (
        o["server_day"], o.get("entry_time", 0), o["candidate"]))
    for outcome in ordered:
        equity *= 1 + RISK_FRACTION * outcome["r"]
        if before_day and outcome["server_day"] < before_day:
            start_of_day = equity
    return equity, start_of_day


_money = format_money


def _today_lots(mine: list[dict], day: str) -> list[float]:
    """Equivalent lot of each of the day's trades, in entry order.

    Each trade is sized from the balance just before it settled,
    the same balance its 20% risk was taken from.
    """
    lots = []
    equity = START_EQUITY
    ordered = sorted(mine, key=lambda o: (
        o["server_day"], o.get("entry_time", 0), o["candidate"]))
    for outcome in ordered:
        if outcome["server_day"] == day \
                and outcome.get("stop_loss") is not None:
            distance = abs(outcome["entry"] - outcome["stop_loss"])
            if distance > 0:
                lots.append(equivalent_lot(equity, distance))
        equity *= 1 + RISK_FRACTION * outcome["r"]
    return lots


def _counts(outcomes: list[dict]) -> str:
    wins = sum(1 for o in outcomes if o["r"] > 0)
    losses = sum(1 for o in outcomes if o["r"] < 0)
    draws = len(outcomes) - wins - losses
    total_r = sum(o["r"] for o in outcomes)
    rate = f" ({wins / len(outcomes):.0%})" if outcomes else ""
    draw_text = f", seri {draws}" if draws else ""
    return (f"{len(outcomes)} trade, menang {wins}{rate}, "
            f"kalah {losses}{draw_text}, total {total_r:+.2f}R")


def _by_candidate(outcomes: list[dict]) -> list[str]:
    grouped = defaultdict(list)
    for outcome in outcomes:
        grouped[outcome["candidate"]].append(outcome)
    return [f"- {name}: {_counts(grouped[name])}"
            for name in sorted(grouped)]


def summarize(outcomes: list[dict], day: str, pending: int = 0) -> str:
    lines = [f"Statistik paper XAU/USD, market close {day}"]
    for version in VERSIONS:
        mine = [o for o in outcomes
                if version_of(o["candidate"]) == version]
        today = [o for o in mine if o["server_day"] == day]
        equity, start_of_day = portfolio(mine, before_day=day)
        change = equity - start_of_day
        sign = "+" if change >= 0 else "-"
        today_pips = sum(pips(o) for o in today)
        lots = _today_lots(mine, day)
        lot_text = ""
        if lots:
            low, high = format_lot(min(lots)), format_lot(max(lots))
            shown = low if low == high else f"{low}-{high}"
            lot_text = f" Lot setara hari ini: {shown} lot."
        lines.append(
            f"Versi {version}: hari ini {_counts(today)}, "
            f"{today_pips:+.0f} pips hari ini.{lot_text} "
            f"Portofolio saya "
            f"{_money(start_of_day)} menjadi {_money(equity)} "
            f"({sign}{_money(abs(change))}). "
            f"Total sejak mulai: {_counts(mine)}.")
        lines += _by_candidate(today)
    if pending:
        lines.append(f"{pending} trade belum bisa dinilai karena data "
                     "harga sesudahnya belum lengkap.")
    lines.append(
        f"Tiap versi portofolio simulasi sendiri, mulai "
        f"{_money(START_EQUITY)} menuju target "
        f"{_money(TARGET_EQUITY)}, risiko 20% dari saldo di tiap "
        "setup. 1R artinya untung atau rugi sebesar jarak entry ke "
        "stop loss, dan 1 pip artinya harga emas bergerak 0,10 "
        "dolar. Angka sudah dikurangi biaya perkiraan. Ini paper "
        "trade, bukan uang sungguhan.")
    return "\n".join(lines)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip()]


def main() -> int:
    now = datetime.now(timezone.utc)
    server_now = now.astimezone(SERVER_TZ)
    close_day = server_now.date()
    if server_now.hour < 23:
        close_day -= timedelta(days=1)

    trades = normalize_trades(_read_jsonl(ROOT / "setups.jsonl"))
    outcomes = _read_jsonl(ROOT / "outcomes.jsonl")
    settled_keys = {o["key"] for o in outcomes}
    open_trades = [t for t in trades if t["key"] not in settled_keys]

    if open_trades:
        # 15m candles judge every version, so a stop or target touched
        # inside the entry hour is timed as closely as the data allows.
        candles = fetch("15", 1000)
        from news_filter import load_calendar
        calendar = load_calendar()
        new = [settle_trade(t, candles, int(now.timestamp()),
                            events=calendar)
               for t in open_trades]
        new = [o for o in new if o]
        if new:
            with open(ROOT / "outcomes.jsonl", "a") as handle:
                for outcome in new:
                    handle.write(json.dumps(outcome) + "\n")
            outcomes += new
            settled_keys |= {o["key"] for o in new}

    pending = sum(1 for t in trades
                  if t["key"] not in settled_keys
                  and t["server_day"] <= str(close_day))
    print(summarize(outcomes, str(close_day), pending))
    return 0


if __name__ == "__main__":
    sys.exit(main())
