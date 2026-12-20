"""Equivalent lot size for the paper portfolios.

Display only: the paper bot sizes every setup by risking 20% of the
version balance, and this module translates that into the lot a
real account would need. One gold lot is 100 ounces, so a $1 price
move is worth $100 per lot.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START_EQUITY = 10.0
RISK_FRACTION = 0.20
BROKER_MIN_LOT = 0.01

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


def format_money(value: float) -> str:
    return f"${value:,.2f}".replace(",", "X").replace(".", ",") \
        .replace("X", ".")


def format_lot(lot: float) -> str:
    text = f"{lot:.4f}".rstrip("0")
    if text.endswith("."):
        text += "000"
    elif len(text.split(".")[1]) < 3:
        text += "0" * (3 - len(text.split(".")[1]))
    return text.replace(".", ",")


def lot_line(balance: float, entry: float, stop_loss: float) -> str:
    lot = equivalent_lot(balance, abs(entry - stop_loss))
    line = (f"Lot setara: {format_lot(lot)} lot "
            f"(risiko {format_money(RISK_FRACTION * balance)} "
            f"dari saldo {format_money(balance)})")
    if lot < BROKER_MIN_LOT:
        line += (", di bawah lot minimum broker 0,01, "
                 "hanya simulasi")
    return line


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
    equity = START_EQUITY
    for outcome in mine:
        equity *= 1 + RISK_FRACTION * outcome["r"]
    return equity
