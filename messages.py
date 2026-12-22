"""Render every user-facing message from one language catalog.

Callers compute values; this module only assembles words. The
language is a constant per branch, never an environment setting,
so a scheduled run cannot send the wrong language by accident.
"""

from __future__ import annotations

import math

import strings_en
import strings_id
from sizing import actual_lot, stop_out_price

LANG = "id"
S = strings_id if LANG == "id" else strings_en


def text(key: str, **values) -> str:
    return S.TEXT[key].format(**values)


def version_label(version: str) -> str:
    return S.VERSION_LABELS.get(version, version)


def num(value: float, digits: int = 2) -> str:
    raw = f"{value:.{digits}f}"
    if S.DECIMAL != ".":
        raw = raw.replace(".", S.DECIMAL)
    return raw


def money(value: float) -> str:
    raw = f"${value:,.2f}"
    if S.DECIMAL != ".":
        raw = raw.replace(",", "X").replace(".", S.DECIMAL) \
            .replace("X", S.THOUSANDS)
    return raw


def signed_money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return sign + money(abs(value))


def lot(value: float) -> str:
    return num(value, 2)


def grouped(value: int, signed: bool = False) -> str:
    raw = f"{value:+,}" if signed else f"{value:,}"
    if S.THOUSANDS != ",":
        raw = raw.replace(",", S.THOUSANDS)
    return raw


def lot_line(balance: float, entry: float, stop_loss: float,
             direction: int) -> str:
    distance = abs(entry - stop_loss)
    size = actual_lot(balance, distance)
    risk_dollars = distance * size * 100
    risk_pct = risk_dollars / balance * 100 if balance > 0 else 0
    line = text(
        "lot_line", lot=lot(size), risk_money=money(risk_dollars),
        risk_pct=f"{math.floor(risk_pct + 0.5):.0f}",
        stop_out_price=num(stop_out_price(
            balance, size, entry, direction)))
    if risk_dollars < balance:
        line += text("lot_line_covered")
    return line
