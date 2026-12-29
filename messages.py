"""Render every user-facing message from one language catalog.

Callers compute values; this module only assembles words. The
language is a constant per branch, never an environment setting,
so a scheduled run cannot send the wrong language by accident.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

import strings_en
import strings_id
from sizing import actual_lot, stop_out_price, version_of

LANG = "en"
MESSAGE_SEPARATOR = "\n=== PESAN BARU ===\n"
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


def _compact_setup(head: str, row: str, label: str,
                   direction: str, entry: float, stop_loss: float,
                   take_profit: float, balance: float,
                   risk_reward: float,
                   notes: list[str]) -> str:
    """The one setup format every version sends, one per message."""
    size = actual_lot(balance, abs(entry - stop_loss))
    gain = abs(take_profit - entry) * size * 100
    loss = abs(entry - stop_loss) * size * 100
    icon = "🟢" if direction == "LONG" else "🔴"
    pct = loss / balance * 100 if balance > 0 else 0
    lines = [
        text("compact_title"),
        head,
        f"Entry {entry:.2f} · Lot {size:.2f}",
        text("compact_valid"),
        f"{icon} {direction} (RR 1:{risk_reward:g})",
        f"TP  {take_profit:.2f}  (+${gain:.2f})",
        f"SL  {stop_loss:.2f}  (-${loss:.2f})",
        f"TF      {text('compact_strategy'):<10} "
        f"{text('compact_win')}  Avg R   {text('compact_trades')}",
        row,
        f"⚠️ {text('compact_risk')}: {label} {pct:.0f}% "
        + ("saldo" if LANG == "id" else "of balance"),
    ]
    if size > 0 and loss >= balance:
        wiped = stop_out_price(balance, size, entry,
                               _direction_int(direction))
        lines.append("🚨 " + text(
            "compact_wiped", price=f"{wiped:.2f}",
            sl=f"{stop_loss:.2f}"))
    lines.append(f"⚠️ {text('compact_fixed_sl')}")
    lines += [f"⚠️ {note}" for note in notes]
    lines.append(f"⚠️ {text('compact_unproven')}")
    lines.append(f"⚠️ {text('compact_margin')}")
    lines.append(f"⚠️ {text('compact_footer')}")
    return "\n".join(lines)


def render_daily_message(record: dict, balance: float) -> str:
    if record["status"] == "stale_decision_candle":
        return text("bot_stale", day=record["decision_day_server"])
    blocks = []
    if record["status"] == "setup":
        entry = sum(record["entry_zone"]) / 2
        notes = [text("compact_rules",
                      rules=", ".join(record["rules_fired"]))]
        if len(record["rules_fired"]) > 1:
            notes.append(text("bot_both_rules").strip())
        blocks.append(_compact_setup(
            "H1 " + ", ".join(record["rules_fired"]),
            f"{'H1':<7} {'Selektif' if LANG == 'id' else 'Selective':<10} "
            f"{text('compact_unproven')}",
            "H1", record["direction"], entry,
            record["stop_loss"], record["take_profit"], balance,
            record["risk_reward"], notes))
    daily = record.get("daily_always")
    if daily:
        blocks.append(_compact_setup(
            "H1 " + text("compact_daily_control"),
            f"{'H1':<7} {'Kontrol' if LANG == 'id' else 'Control':<10} "
            f"{text('compact_unproven')}",
            "H1", daily["direction"], daily["entry"],
            daily["stop_loss"], daily["take_profit"], balance,
            1.5, [text("compact_daily_control")]))
    if not blocks:
        return text("bot_no_setup",
                    day=record.get("decision_day_server", ""))
    return MESSAGE_SEPARATOR.join(blocks)


def render_whale_message(record: dict, balance: float) -> str:
    crowd = text("whale_long_crowd"
                 if record["whale_direction"] == 1
                 else "whale_short_crowd")
    label = version_label(version_of("whale_fade_donchian"))
    note = text(
        "compact_whale_note", crowd=crowd,
        report_date=record["cot_report_date"],
        net=grouped(record["cot_net"]),
        change=grouped(record["cot_change_4w"], signed=True))
    return _compact_setup(
        f"{label} Donchian",
        f"{'H1':<7} {'Donchian':<10} {text('compact_unproven')}",
        label, record["direction"], record["entry_reference"],
        record["stop_loss"], record["take_profit"], balance,
        1.5, [note])


def render_hourly_meta(candidate: str, reason: str, prob: float,
                       entry: float, stop_loss: float,
                       take_profit: float, balance: float,
                       direction: int, family: str) -> str:
    rr = 1.0 if family == "bollinger" else 1.5
    return _compact_setup(
        f"H1 {candidate} (AI {prob:.0%})",
        f"{'H1':<7} {family.capitalize():<10} "
        f"{text('compact_ai', prob=f'{prob:.0%}')}",
        "H1", "LONG" if direction == 1 else "SHORT", entry,
        stop_loss, take_profit, balance, rr,
        [f"{reason}", text("compact_ai_note")])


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


def _compact_row(item: dict) -> str:
    record = item["record"]
    label = version_label(version_of(record["candidate"]))
    family = record["candidate"].rsplit("_", 1)[1].capitalize()
    stats = item.get("stats")
    if stats:
        return (f"{label:<7} {family:<10} "
                f"{stats['win_rate_pct']:.1f}%   "
                f"{stats['expectancy_r']:+.3f}  "
                f"{stats['n_trades']}")
    prob = f"{record.get('model_probability', 0):.0%}"
    note = text("compact_news" if record.get("news_filter")
                else "compact_ai", prob=prob)
    return f"{label:<7} {family:<10} {note}"


def render_lower_messages(items: list[dict]) -> str:
    """One setup per message, separated by MESSAGE_SEPARATOR.

    The delivery worker splits on the separator and sends each
    setup as its own WhatsApp message.
    """
    by_entry: dict[float, set] = {}
    for item in items:
        r = item["record"]
        by_entry.setdefault(
            round(r["entry_reference"], 2), set()).add(r["direction"])
    blocks = []
    for item in items:
        r = item["record"]
        entry = r["entry_reference"]
        tp, sl = r["take_profit"], r["stop_loss"]
        label = version_label(version_of(r["candidate"]))
        family = r["candidate"].rsplit("_", 1)[1].capitalize()
        stats = item.get("stats")
        if stats:
            head = (f"{label} {family} "
                    f"({stats['win_rate_pct']:.1f}%)")
        else:
            prob = f"{r.get('model_probability', 0):.0%}"
            note = text("compact_news" if r.get("news_filter")
                        else "compact_ai", prob=prob)
            head = f"{label} {family} ({note})"
        size = actual_lot(item["balance"], abs(entry - sl))
        gain = abs(tp - entry) * size * 100
        loss = abs(entry - sl) * size * 100
        icon = "🟢" if r["direction"] == "LONG" else "🔴"
        lines = [
            text("compact_title"),
            head,
            f"Entry {entry:.2f} · Lot {size:.2f}",
            text("compact_valid"),
            f"{icon} {r['direction']} "
            f"(RR 1:{item['risk_reward']:g})",
            f"TP  {tp:.2f}  (+${gain:.2f})",
            f"SL  {sl:.2f}  (-${loss:.2f})",
            f"TF      {text('compact_strategy'):<10} "
            f"{text('compact_win')}  Avg R   "
            f"{text('compact_trades')}",
            _compact_row(item),
        ]
        pct = loss / item["balance"] * 100 \
            if item["balance"] > 0 else 0
        lines.append(
            f"⚠️ {text('compact_risk')}: {label} {pct:.0f}% saldo"
            if LANG == "id" else
            f"⚠️ {text('compact_risk')}: {label} {pct:.0f}% "
            "of balance")
        if len(by_entry[round(entry, 2)]) > 1:
            lines.append(f"⚠️ {text('compact_opposite')}")
        if size > 0 and loss >= item["balance"]:
            wiped = stop_out_price(
                item["balance"], size, entry,
                _direction_int(r["direction"]))
            lines.append("🚨 " + text(
                "compact_wiped", price=f"{wiped:.2f}",
                sl=f"{sl:.2f}"))
        lines.append(f"⚠️ {text('compact_fixed_sl')}")
        if "model_probability" in r:
            lines.append(f"⚠️ {text('compact_ai_note')}")
        if r.get("next_event_name"):
            when = datetime.fromisoformat(
                r["next_event_time_utc"]).astimezone(
                ZoneInfo(S.EVENT_TZ))
            lines.append("⚠️ " + text(
                "compact_news_event",
                name=r["next_event_name"],
                when=f"{when:%d %b %H:%M}",
                tz=S.EVENT_TZ_LABEL))
        if r.get("calendar_stale"):
            lines.append(f"⚠️ {text('compact_calendar_stale')}")
        if stats and stats["expectancy_r"] < 0:
            lines.append(f"⚠️ {text('compact_negative')}")
        elif not stats:
            lines.append(f"⚠️ {text('compact_no_backtest')}")
        lines.append(f"⚠️ {text('compact_margin')}")
        lines.append(f"⚠️ {text('compact_footer')}")
        blocks.append("\n".join(lines))
    return MESSAGE_SEPARATOR.join(blocks)

def render_counts(n: int, wins: int, losses: int, draws: int,
                  total_r: float) -> str:
    rate = f" ({wins / n:.0%})" if n else ""
    draw_text = text("counts_draw", draws=draws) if draws else ""
    return text("counts", n=n, wins=wins, rate=rate, losses=losses,
                draw_text=draw_text, total_r=f"{total_r:+.2f}")


def render_settle_summary(day: str, rows: list[dict], pending: int,
                          start_equity: float,
                          target_equity: float) -> str:
    today = [t for row in rows for t in row.get("today_trades", [])]
    lines = [text("daily_title") + f" · {day}"]
    if not today:
        lines.append(text("daily_none"))
    else:
        wins = sum(1 for t in today if t["pnl"] > 0)
        pnl = sum(t["pnl"] for t in today)
        directions = {t["direction"] for t in today}
        if wins == 0 and len(directions) == 1:
            lines.append(text(
                "daily_alllose",
                direction=next(iter(directions)), n=len(today),
                pnl=signed_money(pnl)))
        else:
            lines.append(text(
                "daily_summary", n=len(today), wins=wins,
                pnl=signed_money(pnl)))
        lines += ["", f"{text('daily_version'):<16} "
                  f"{text('daily_entry'):>7}  "
                  f"{text('daily_result')}"]
        for trade in today:
            skull = " 💀" if trade["exit_reason"] in (
                "stop_out", "version_dead") else ""
            lines.append(
                f"{version_label(trade['version']):<16} "
                f"{trade['entry']:>7.2f}  "
                f"{signed_money(trade['pnl'])}{skull}")
        if any(t["exit_reason"] in ("stop_out", "version_dead")
               for t in today):
            lines += ["", text("daily_dead")]
    lines += ["", f"{text('daily_version'):<16} "
              f"{text('daily_trade'):>5} {text('daily_win'):>6}  "
              f"{text('daily_result'):<8} {text('daily_balance'):<8} "
              f"{text('daily_total'):>5} {text('daily_capital')} "
              f"{text('daily_lot')} {text('daily_pips')}"]
    for row in rows:
        dead = " 💀" if row["equity"] <= 0 else ""
        if row["lots"]:
            low, high = lot(min(row["lots"])), lot(max(row["lots"]))
            lot_text = low if low == high else f"{low}-{high}"
        else:
            lot_text = "-"
        lines.append(
            f"{version_label(row['version']):<16} "
            f"{row['n_today']:>5} {row['wins_today']:>6}  "
            f"{signed_money(row['pnl_today']):<8} "
            f"{money(row['equity']) + dead:<8} "
            f"{row['n_total']:>5} {money(row['capital'])} "
            f"{lot_text} {row['pips']:+.0f}")
        lines += [f"  {line}" for line in row["by_candidate"]]
    if pending:
        lines += ["", text("daily_pending", pending=pending)]
    lines += ["", text(
        "daily_totals",
        balance=money(sum(r["equity"] for r in rows)),
        capital=money(sum(r["capital"] for r in rows))),
        f"⚠️ {text('daily_cost')}",
        text("daily_footer")]
    return "\n".join(lines)


def render_hit(trade: dict, kind: str, both: bool, level: float,
               result_r: float, pips: float,
               dollars: float) -> str:
    name = S.HIT_NAMES[kind]
    lines = [text(
        "hit_message",
        label=version_label(version_of(trade["candidate"])),
        name=name, candidate=trade["candidate"],
        direction="LONG" if trade["direction"] == 1 else "SHORT",
        entry=num(trade["entry"]), level=num(level),
        pips=f"{pips:+.0f}", result_r=num(result_r),
        sign="+" if dollars >= 0 else "-",
        money=money(abs(dollars)))]
    if both:
        lines.append(text("hit_both"))
    return "\n".join(lines)


def render_hit_report(blocks: list[str]) -> str:
    """One hit per message, footer repeated in each."""
    return MESSAGE_SEPARATOR.join(
        block + "\n" + text("hit_footer") for block in blocks)


def _explain(review: dict) -> str:
    mfe = review["mfe_pips"]
    minutes = review["minutes_to_exit"]
    when = (text("explain_when_minutes", minutes=minutes)
            if minutes >= 15 else text("explain_when_soon"))
    favorable = (text("explain_favorable", mfe=mfe) if mfe >= 5
                 else text("explain_barely"))
    day_move = review["day_move_pips"]
    return text(
        f"explain_{review['category']}", mfe=mfe, when=when,
        favorable=favorable,
        adverse=f"{abs(review['exit'] - review['entry']) / 0.10:.0f}",
        target_pips=review["target_pips"],
        moved=text("explain_moved_up" if day_move > 0
                   else "explain_moved_down"),
        day_move=abs(day_move), direction=review["direction"])


def render_loss_reviews(week: list[dict], events: int,
                        top_category: str | None, top_count: int,
                        threshold_met: bool) -> str:
    lines = [text("loss_title")]
    if not week:
        lines.append(text("loss_empty"))
    groups: dict[tuple, list[dict]] = {}
    for review in week:
        key = (review["server_day"], review["direction"],
               round(review["entry"], 2), review["exit_reason"],
               round(review["exit"], 2), review["category"])
        groups.setdefault(key, []).append(review)
    for group in groups.values():
        first = group[0]
        names = ", ".join(text(
            "loss_names_item",
            label=version_label(r["version"]),
            candidate=r["candidate"]) for r in group)
        total = sum(r["pnl_usd"] or 0 for r in group)
        day = date.fromisoformat(first["server_day"])
        lines.append(text(
            "loss_group", day_name=S.DAY_NAMES[day.weekday()],
            date=f"{day:%d-%m}", names=names,
            direction=first["direction"],
            entry=f"{first['entry']:.2f}",
            money=signed_money(total), explain=_explain(first)))
        if len(group) > 1:
            lines.append(text("loss_group_note", n=len(group)))
    if events and top_category is not None:
        lines.append(text(
            "loss_pattern", events=events,
            label=S.CATEGORY_LABELS[top_category], count=top_count,
            share=f"{top_count / events:.0%}"))
        if threshold_met:
            lines.append(text("loss_threshold"))
    lines.append(text("loss_update_rule"))
    return "\n".join(lines)


def render_loss_midweek() -> str:
    return text("loss_midweek")
