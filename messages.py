"""Render every user-facing message from one language catalog.

Callers compute values; this module only assembles words. The
language is a constant per branch, never an environment setting,
so a scheduled run cannot send the wrong language by accident.
"""

from __future__ import annotations

import math
from datetime import datetime
from zoneinfo import ZoneInfo

import strings_en
import strings_id
from sizing import actual_lot, stop_out_price, version_of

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


def _fixed_sl_note() -> str:
    return text("fixed_sl_note")


def _direction_int(direction: str) -> int:
    return 1 if direction == "LONG" else -1


def render_daily_message(record: dict, balance: float) -> str:
    if record["status"] == "stale_decision_candle":
        return text("bot_stale", day=record["decision_day_server"])
    daily = record.get("daily_always")
    daily_text = ""
    if daily:
        daily_text = text(
            "daily_setup", direction=daily["direction"],
            fixed_sl_note=_fixed_sl_note(), entry=daily["entry"],
            stop_loss=daily["stop_loss"],
            take_profit=daily["take_profit"],
            lot_line=lot_line(balance, daily["entry"],
                              daily["stop_loss"],
                              _direction_int(daily["direction"])))
    if record["status"] != "setup":
        return text("bot_no_setup",
                    day=record.get("decision_day_server", "")) \
            + daily_text
    confidence = _fixed_sl_note()
    if len(record["rules_fired"]) > 1:
        confidence += text("bot_both_rules")
    return text(
        "bot_setup", direction=record["direction"],
        rules=", ".join(record["rules_fired"]),
        confidence=confidence,
        entry_low=record["entry_zone"][0],
        entry_high=record["entry_zone"][1],
        stop_loss=record["stop_loss"],
        take_profit=record["take_profit"],
        lot_line=lot_line(balance, sum(record["entry_zone"]) / 2,
                          record["stop_loss"], -1),
        risk_reward=record["risk_reward"],
        valid_until=record["valid_until"],
        invalidation=record["invalidation"]) + daily_text


def render_whale_message(record: dict, balance: float) -> str:
    crowd = text("whale_long_crowd"
                 if record["whale_direction"] == 1
                 else "whale_short_crowd")
    return text(
        "whale_setup", direction=record["direction"],
        label=version_label(version_of("whale_fade_donchian")),
        crowd=crowd, report_date=record["cot_report_date"],
        net=grouped(record["cot_net"]),
        change=grouped(record["cot_change_4w"], signed=True),
        fixed_sl_note=_fixed_sl_note(),
        entry=f"{record['entry_reference']:.2f}",
        stop_loss=f"{record['stop_loss']:.2f}",
        take_profit=f"{record['take_profit']:.2f}",
        lot_line=lot_line(balance, record["entry_reference"],
                          record["stop_loss"],
                          _direction_int(record["direction"])))


def render_hourly_meta(candidate: str, reason: str, prob: float,
                       entry: float, stop_loss: float,
                       take_profit: float, balance: float,
                       direction: int, family: str) -> str:
    return text(
        "hourly_meta",
        direction="LONG" if direction == 1 else "SHORT",
        candidate=candidate, reason=reason, prob=f"{prob:.0%}",
        fixed_sl_note=_fixed_sl_note(), entry=f"{entry:.2f}",
        stop_loss=f"{stop_loss:.2f}",
        take_profit=f"{take_profit:.2f}",
        lot_line=lot_line(balance, entry, stop_loss, direction),
        rr=text("rr_bollinger" if family == "bollinger"
                else "rr_default"))


def render_lower_message(record: dict, balance: float,
                         stats: dict | None,
                         risk_reward: float) -> str:
    if record.get("news_filter") == "passed":
        history = text(
            "lower_news_history",
            prob=f"{record['model_probability']:.0%}",
            fixed_sl_note=_fixed_sl_note())
        if record.get("next_event_name"):
            when = datetime.fromisoformat(
                record["next_event_time_utc"]) \
                .astimezone(ZoneInfo(S.EVENT_TZ))
            history += text(
                "lower_next_event", name=record["next_event_name"],
                when=f"{when:%d %b %H:%M}",
                tz_label=S.EVENT_TZ_LABEL)
        if record.get("calendar_stale"):
            history += text("lower_calendar_stale")
    elif "model_probability" in record:
        history = text(
            "lower_ai_history",
            prob=f"{record['model_probability']:.0%}",
            fixed_sl_note=_fixed_sl_note())
    else:
        history = text(
            "lower_raw_history",
            win_rate=num(stats["win_rate_pct"], 1),
            n_trades=stats["n_trades"],
            expectancy=num(stats["expectancy_r"], 3))
    label = version_label(version_of(record["candidate"]))
    return text(
        "lower_setup", direction=record["direction"], label=label,
        candidate=record["candidate"], history=history,
        entry=f"{record['entry_reference']:.2f}",
        stop_loss=f"{record['stop_loss']:.2f}",
        take_profit=f"{record['take_profit']:.2f}",
        lot_line=lot_line(balance, record["entry_reference"],
                          record["stop_loss"],
                          _direction_int(record["direction"])),
        risk_reward=num(risk_reward, 1))
