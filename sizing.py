"""Realistic broker sizing for the paper portfolios.

Exness Standard constraints: minimum lot 0.01, lot step 0.01, one
gold lot is 100 ounces so a $1 price move is worth $100 per lot,
stop-out at 0% equity. Target risk stays 20% of the version
balance, but the actual lot is the equivalent lot rounded down to
broker steps with the 0.01 minimum applied, so at a $10 balance
the real risk per setup is far above 20%. Stop loss distance is
fixed at 52.5 pips (1 pip = 0.10 price units, so 5.25) for every
version; take profit keeps each family's risk:reward.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START_EQUITY = 10.0
RISK_FRACTION = 0.20
BROKER_MIN_LOT = 0.01
LOT_STEP = 0.01
# Spread 0.20 observed by the owner on Exness Standard, plus
# slippage 0.05 per side, in price units per round trip.
COST_PRICE = 0.30
FIXED_SL_DISTANCE = 5.25
FAMILY_RR = {"donchian": 1.5, "macd": 1.5, "bollinger": 1.0}

VERSIONS = ("H1", "M30", "M15", "M30-AI", "M15-AI",
            "M15-AI + Berita", "Lawan Paus (H1)")


def version_of(candidate: str) -> str:
    """Each version keeps its own simulated portfolio."""
    if candidate.startswith("m15_news_"):
        return "M15-AI + Berita"
    if candidate.startswith("whale_fade_"):
        return "Lawan Paus (H1)"
    if candidate.startswith("m15_ai_"):
        return "M15-AI"
    if candidate.startswith("m30_ai_"):
        return "M30-AI"
    if candidate.startswith("m15_"):
        return "M15"
    if candidate.startswith("m30_"):
        return "M30"
    return "H1"


def equivalent_lot(balance: float, stop_distance: float) -> float:
    return RISK_FRACTION * balance / (stop_distance * 100)


def actual_lot(balance: float, stop_distance: float) -> float:
    """Broker lot: equivalent rounded down to 0.01 steps, min 0.01.

    A dead version (balance at or below zero) gets no lot and
    takes no new setups.
    """
    if balance <= 0:
        return 0.0
    steps = math.floor(
        equivalent_lot(balance, stop_distance) / LOT_STEP + 1e-9)
    return round(max(BROKER_MIN_LOT, steps * LOT_STEP), 2)


def stop_out_price(balance: float, lot: float, entry: float,
                   direction: int) -> float:
    """Price where floating loss plus costs eats the whole balance."""
    adverse = balance / (lot * 100) - COST_PRICE
    return entry - direction * adverse


def fixed_levels(entry: float, direction: int,
                 family: str) -> tuple[float, float]:
    """Stop loss and take profit at the fixed 52.5 pip distance."""
    rr = FAMILY_RR.get(family, 1.5)
    stop_loss = entry - direction * FIXED_SL_DISTANCE
    take_profit = entry + direction * FIXED_SL_DISTANCE * rr
    return round(stop_loss, 3), round(take_profit, 3)


def format_money(value: float) -> str:
    return f"${value:,.2f}".replace(",", "X").replace(".", ",") \
        .replace("X", ".")


def format_lot(lot: float) -> str:
    text = f"{lot:.2f}"
    return text.replace(".", ",")


def _num(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def lot_line(balance: float, entry: float, stop_loss: float,
             direction: int) -> str:
    distance = abs(entry - stop_loss)
    lot = actual_lot(balance, distance)
    risk_dollars = distance * lot * 100
    risk_pct = risk_dollars / balance * 100 if balance > 0 else 0
    line = (f"Lot: {format_lot(lot)} lot "
            f"(risiko sampai stop loss {format_money(risk_dollars)}, "
            f"{math.floor(risk_pct + 0.5):.0f}% saldo; saldo habis "
            "bila harga melawan "
            f"sampai {_num(stop_out_price(balance, lot, entry, direction))})")
    if risk_dollars < balance:
        line += ", stop loss tercapai sebelum saldo habis"
    return line


def _outcome_pnl(outcome: dict, equity_before: float) -> float:
    if outcome.get("pnl_usd") is not None:
        return float(outcome["pnl_usd"])
    return RISK_FRACTION * equity_before * outcome["r"]


def load_deposits(version: str,
                  deposits_path: Path | None = None) -> list[dict]:
    """Round revival deposits for a version, oldest first.

    A deposit restarts a dead version with fresh paper equity as a
    new round; earlier rounds stay in outcomes.jsonl untouched.
    """
    path = deposits_path or ROOT / "deposits.jsonl"
    try:
        rows = [json.loads(line)
                for line in path.read_text().splitlines()
                if line.strip()]
    except (OSError, ValueError):
        return []
    mine = [r for r in rows if r.get("version") == version]
    mine.sort(key=lambda r: (r.get("server_day", ""),
                             r.get("entry_time", 0)))
    return mine


def current_balance(version: str,
                    outcomes_path: Path | None = None) -> float:
    """Version balance from settled outcomes, $10 if unavailable.

    Never raises: a setup message must go out even if the outcomes
    file is missing or unreadable.
    """
    path = outcomes_path or ROOT / "outcomes.jsonl"
    try:
        rows = [json.loads(line)
                for line in path.read_text().splitlines()
                if line.strip()]
    except (OSError, ValueError):
        return START_EQUITY
    mine = [r for r in rows
            if version_of(r.get("candidate", "")) == version]
    mine.sort(key=lambda o: (o.get("server_day", ""),
                             o.get("entry_time", 0),
                             o.get("candidate", "")))
    # Deposits apply in time order alongside trade outcomes; the
    # pnl fallback only matters for pre-realistic outcomes.
    timeline = sorted(
        [(o.get("server_day", ""), o.get("entry_time", 0), "trade", o)
         for o in mine]
        + [(d.get("server_day", ""), d.get("entry_time", 0),
            "deposit", d) for d in load_deposits(version)],
        key=lambda item: (item[0], item[1]))
    equity = START_EQUITY
    for _, _, kind, row in timeline:
        amount = (float(row["amount_usd"]) if kind == "deposit"
                  else _outcome_pnl(row, equity))
        equity = max(0.0, equity + amount)
    return equity


def is_dead(version: str,
            outcomes_path: Path | None = None) -> bool:
    return current_balance(version, outcomes_path) <= 0
