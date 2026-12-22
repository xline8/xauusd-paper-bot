"""Settle paper trades at market close and print win/loss statistics.

Reads every setup the bots recorded in setups.jsonl, works out how
each paper trade would have ended (take profit, stop loss,
stop-out when the floating loss eats the version balance, or the
23:00 broker-server close, whichever came first), and appends the
result to outcomes.jsonl. A candle that touches both an adverse
and a favorable level counts as the adverse one. Lot size follows
real broker rules (minimum 0.01, step 0.01); costs are spread 0.20
plus slippage 0.05 per side, 0.30 price units per round trip.
Dollar profit and balance are primary; R is kept for comparison.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import fetch
from messages import lot as format_lot
from messages import money as format_money
from sizing import (COST_PRICE, RISK_FRACTION, START_EQUITY,
                    VERSIONS, actual_lot, load_deposits,
                    stop_out_price, version_of)

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")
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
                 balance: float = START_EQUITY,
                 ) -> dict | None:
    """Outcome of one trade, or None while it cannot be judged yet.

    Balance is the version balance before this trade in settlement
    order; it sets the broker lot and the stop-out level.
    """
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
    risk = abs(trade["entry"] - trade["stop_loss"])
    lot = actual_lot(balance, risk)
    so_price = stop_out_price(balance, lot, trade["entry"], direction) \
        if lot > 0 else None
    # The nearer adverse level is hit first on the way through.
    if so_price is not None and abs(so_price - trade["entry"]) < risk:
        adverse_price, adverse_reason = so_price, "stop_out"
    else:
        adverse_price, adverse_reason = trade["stop_loss"], "stop_loss"
    exit_price = exit_reason = None
    for candle in judged:
        hit_adverse = (candle["low"] <= adverse_price
                       if direction == 1
                       else candle["high"] >= adverse_price)
        hit_target = (candle["high"] >= trade["take_profit"]
                      if direction == 1
                      else candle["low"] <= trade["take_profit"])
        if hit_adverse:
            exit_price, exit_reason = adverse_price, adverse_reason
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

    result_r = direction * (exit_price - trade["entry"]) / risk \
        - COST_PRICE / risk
    pnl = direction * (exit_price - trade["entry"]) * lot * 100 \
        - COST_PRICE * lot * 100
    if lot == 0:
        exit_reason = "version_dead"
        pnl = 0.0
    return {
        "key": trade["key"],
        "candidate": trade["candidate"],
        "version": version_of(trade["candidate"]),
        "server_day": trade["server_day"],
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry": trade["entry"],
        "stop_loss": trade["stop_loss"],
        "exit": round(exit_price, 3),
        "exit_reason": exit_reason,
        "entry_time": trade["entry_time"],
        "lot": lot,
        "stop_out_price": round(so_price, 3) if so_price else None,
        "pnl_usd": round(pnl, 2),
        "balance_after": round(max(0.0, balance + pnl), 2),
        "r": round(result_r, 4),
        "settled_at": datetime.fromtimestamp(
            now_ts, timezone.utc).isoformat(),
    }


def pips(outcome: dict) -> float:
    direction = 1 if outcome["direction"] == "LONG" else -1
    return direction * (outcome["exit"] - outcome["entry"]) / PIP_SIZE


def _pnl(outcome: dict, equity_before: float) -> float:
    if outcome.get("pnl_usd") is not None:
        return float(outcome["pnl_usd"])
    return RISK_FRACTION * equity_before * outcome["r"]


def portfolio(outcomes: list[dict],
              before_day: str | None = None,
              version: str | None = None) -> tuple[float, float]:
    """Balance after every trade, and at a day's start.

    Dollar profit from the realistic lot is primary; older outcomes
    without it fall back to the 20% risk compounding. Trades settle
    in entry order, balance never below zero. Round revival
    deposits add equity in time order but are not trades.
    """
    equity = START_EQUITY
    start_of_day = START_EQUITY
    deposits = load_deposits(version) if version else []
    timeline = sorted(
        [(o["server_day"], o.get("entry_time", 0), "trade", o)
         for o in outcomes]
        + [(d["server_day"], d.get("entry_time", 0), "deposit", d)
           for d in deposits],
        key=lambda item: (item[0], item[1]))
    for day, _, kind, row in timeline:
        amount = (float(row["amount_usd"]) if kind == "deposit"
                  else _pnl(row, equity))
        equity = max(0.0, equity + amount)
        if before_day and day < before_day:
            start_of_day = equity
    return equity, start_of_day


_money = format_money


def _today_lots(mine: list[dict], day: str) -> list[float]:
    """Actual broker lot of each of the day's trades, in entry order."""
    lots = []
    equity = START_EQUITY
    ordered = sorted(mine, key=lambda o: (
        o["server_day"], o.get("entry_time", 0), o["candidate"]))
    for outcome in ordered:
        if outcome["server_day"] == day:
            if outcome.get("lot") is not None:
                if outcome["lot"] > 0:
                    lots.append(outcome["lot"])
            elif outcome.get("stop_loss") is not None:
                distance = abs(outcome["entry"] - outcome["stop_loss"])
                if distance > 0:
                    lots.append(actual_lot(equity, distance))
        equity = max(0.0, equity + _pnl(outcome, equity))
    return lots


def _today_pnl(mine: list[dict], day: str) -> float:
    equity = START_EQUITY
    total = 0.0
    ordered = sorted(mine, key=lambda o: (
        o["server_day"], o.get("entry_time", 0), o["candidate"]))
    for outcome in ordered:
        pnl = _pnl(outcome, equity)
        if outcome["server_day"] == day:
            total += pnl
        equity = max(0.0, equity + pnl)
    return total


def _counts(outcomes: list[dict]) -> str:
    def won(o):
        return o["pnl_usd"] > 0 if o.get("pnl_usd") is not None \
            else o["r"] > 0

    def lost(o):
        return o["pnl_usd"] < 0 if o.get("pnl_usd") is not None \
            else o["r"] < 0

    wins = sum(1 for o in outcomes if won(o))
    losses = sum(1 for o in outcomes if lost(o))
    draws = len(outcomes) - wins - losses
    total_r = sum(o["r"] for o in outcomes)
    rate = f" ({wins / len(outcomes):.0%})" if outcomes else ""
    draw_text = f", drew {draws}" if draws else ""
    return (f"{len(outcomes)} trades, won {wins}{rate}, "
            f"lost {losses}{draw_text}, total {total_r:+.2f}R")


def _by_candidate(outcomes: list[dict]) -> list[str]:
    grouped = defaultdict(list)
    for outcome in outcomes:
        grouped[outcome["candidate"]].append(outcome)
    return [f"- {name}: {_counts(grouped[name])}"
            for name in sorted(grouped)]


def summarize(outcomes: list[dict], day: str, pending: int = 0) -> str:
    lines = [f"XAU/USD paper statistics, market close {day}"]
    for version in VERSIONS:
        mine = [o for o in outcomes
                if version_of(o["candidate"]) == version]
        today = [o for o in mine if o["server_day"] == day]
        equity, start_of_day = portfolio(mine, before_day=day,
                                         version=version)
        change = equity - start_of_day
        sign = "+" if change >= 0 else "-"
        today_pips = sum(pips(o) for o in today)
        lots = _today_lots(mine, day)
        lot_text = ""
        if lots:
            low, high = format_lot(min(lots)), format_lot(max(lots))
            shown = low if low == high else f"{low}-{high}"
            lot_text = f" Lot today: {shown} lot."
        pnl_today = _today_pnl(mine, day)
        pnl_sign = "+" if pnl_today >= 0 else "-"
        dead_text = (" Status: exhausted; this version has "
                     "stopped and takes no new setups."
                     if equity <= 0 else "")
        lines.append(
            f"{version} version: today {_counts(today)}, "
            f"{today_pips:+.0f} pips today, result today "
            f"{pnl_sign}{_money(abs(pnl_today))}.{lot_text} "
            f"Portfolio "
            f"{_money(start_of_day)} to {_money(equity)} "
            f"({sign}{_money(abs(change))}).{dead_text} "
            f"Total since start: {_counts(mine)}.")
        lines += _by_candidate(today)
    if pending:
        lines.append(f"{pending} trades cannot be judged yet "
                     "because later price data is incomplete.")
    lines.append(
        f"Each version has its own simulated portfolio, "
        f"starting at {_money(START_EQUITY)} toward a "
        f"{_money(TARGET_EQUITY)} target, under realistic broker "
        "rules: 0.01 minimum lot in 0.01 steps, 20% target risk "
        "per setup but the minimum lot can push real risk far "
        "above that, and positions are force-closed when the "
        "floating loss wipes out the balance (stop-out). Costs "
        "of 0.20 spread plus 0.05 slippage per side are already "
        "deducted. 1R means profit or loss equal to the entry "
        "to stop loss distance, and 1 pip means gold moved "
        "0.10 dollars. This is paper trading, not real money.")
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
        balances = {v: portfolio(
            [o for o in outcomes
             if version_of(o["candidate"]) == v], version=v)[0]
            for v in VERSIONS}
        new = []
        for trade in sorted(open_trades, key=lambda t: (
                t["server_day"], t["entry_time"], t["candidate"])):
            version = version_of(trade["candidate"])
            outcome = settle_trade(
                trade, candles, int(now.timestamp()),
                events=calendar, balance=balances[version])
            if outcome:
                new.append(outcome)
                balances[version] = outcome["balance_after"]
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
