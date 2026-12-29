"""M15 trend-filtered paper versions, separate from the main bot.

Three families (donchian, bollinger, macd) on M15 with a 30 pip
stop (3 USD risk at the 0.01 minimum lot), family risk:reward
targets, a big-trend filter (LONG only above the H1 EMA200 of
closed hourly candles, SHORT only below it), the news-event
filter, and the merged filters below (rules version 2).

Merged filters, frozen 2026-12-30, not backtested as a set:
- Dollar and yield direction: last closed H1 close of TVC:DXY
  and TVC:US10Y against their own H1 EMA200, the same yardstick
  as the gold trend filter. LONG is blocked while both sit
  above their EMA200 (both rising against gold), SHORT while
  both sit below. Missing or short macro data blocks the setup.
- Cheatsheet patterns: the 18 frozen shapes from the research
  test (0 of 72 cells) on M15. A pattern event against the
  setup direction on the signal candle or the one before blocks
  it; a same-direction pattern is recorded by name. No pattern
  is required, patterns are rare and unproven.
- Support/resistance zones: zones, not lines. The freshest
  fractal swing high above entry within 48 closed H1 candles
  forms a resistance zone half an H1 ATR14 wide below the swing;
  LONG is blocked inside that zone or within one stop distance
  under it, unless an H1 body already closed above the swing
  (zone broken). Mirror rule for swing lows and SHORT. Each family keeps its own 10 USD paper portfolio in its
own record files, so the seven main versions and their reports
are untouched.

Historical backtest (validation 2022-2023, costs 0.30 USD per
trade) lost money for every family; see RECORD below. These are
unproven evidence collectors, not proven setups. A dead family
restarts automatically as a new round with fresh paper equity;
earlier rounds stay recorded and counted in total capital.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bot import daily_atr_unit, fetch  # noqa: E402
from hit_check import adverse_level, detect_hit  # noqa: E402
from lower_bot import build_bars  # noqa: E402
from messages import (LANG, MESSAGE_SEPARATOR, money, num,  # noqa: E402
                      signed_money, text)
from patterns import detect_patterns, swings
from news_filter import (blocking_event, calendar_stale,  # noqa: E402
                         event_window, load_calendar, next_event)
from settle import _early_close, normalize_trades  # noqa: E402
from sizing import COST_PRICE, FAMILY_RR, actual_lot  # noqa: E402
from sizing import stop_out_price  # noqa: E402
from strategies import TEXTBOOK, generate  # noqa: E402

SERVER_TZ = ZoneInfo("Europe/Bucharest")
FAMILIES = ("donchian", "bollinger", "macd")
START_EQUITY = 10.0
SL_DISTANCE = 3.0  # 30 pips, 3 USD at the 0.01 minimum lot
RULES_VERSION = 2
MACRO_SYMBOLS = {"dollar": "TVC:DXY", "yield_10y": "TVC:US10Y"}
ZONE_MAX_AGE_H1 = 48
# Validation 2022-2023, SL 30 pips plus H1 EMA200 trend filter,
# costs 0.30 USD per trade. All three families lost money.
RECORD = {
    "donchian": {"win_rate_pct": 39.0, "usd_per_trade": -0.380,
                 "n_trades": 1811},
    "bollinger": {"win_rate_pct": 46.8, "usd_per_trade": -0.487,
                  "n_trades": 645},
    "macd": {"win_rate_pct": 40.6, "usd_per_trade": -0.253,
             "n_trades": 1039},
}


def _t(id_text: str, en_text: str) -> str:
    return id_text if LANG == "id" else en_text


def label(family: str) -> str:
    return f"M15 {_t('Tren', 'Trend')} {family.capitalize()}"


def _read_jsonl(path: Path) -> list[dict]:
    try:
        return [json.loads(line)
                for line in path.read_text().splitlines()
                if line.strip()]
    except (OSError, ValueError):
        return []


def _append_jsonl(path: Path, record: dict) -> None:
    with open(path, "a") as handle:
        handle.write(json.dumps(record) + "\n")


def balance(family: str, root: Path = ROOT) -> float:
    """Family balance from settled outcomes plus round deposits."""
    events = [(row["entry_time"], float(row["amount_usd"]))
              for row in _read_jsonl(root / "trend_deposits.jsonl")
              if row["family"] == family]
    events += [(row["entry_time"], float(row["pnl_usd"]))
               for row in _read_jsonl(root / "trend_outcomes.jsonl")
               if row["family"] == family]
    equity = START_EQUITY
    for _, amount in sorted(events):
        equity = max(0.0, equity + amount)
    return equity if equity >= 0.005 else 0.0


def capital(family: str, root: Path = ROOT) -> float:
    return START_EQUITY + sum(
        float(row["amount_usd"])
        for row in _read_jsonl(root / "trend_deposits.jsonl")
        if row["family"] == family)


def revive_dead(root: Path = ROOT,
                now: datetime | None = None) -> list[str]:
    """Refill every dead family with a fresh 10 USD paper round."""
    now = now or datetime.now(timezone.utc)
    revived = []
    for family in FAMILIES:
        if balance(family, root) > 0:
            continue
        deposits = [row for row in
                    _read_jsonl(root / "trend_deposits.jsonl")
                    if row["family"] == family]
        _append_jsonl(root / "trend_deposits.jsonl", {
            "family": family,
            "round": len(deposits) + 2,
            "amount_usd": START_EQUITY,
            "entry_time": int(now.timestamp()),
            "reason": "auto-revived dead version as round "
                      f"{len(deposits) + 2}; earlier rounds kept",
            "recorded_at": now.isoformat(),
        })
        revived.append(family)
    return revived


def ema200_h1(hourly: list[dict], now_ts: int) -> float | None:
    """EMA200 of closed hourly closes, None without enough data."""
    closed = [c for c in hourly if c["time"] + 3600 <= now_ts]
    if len(closed) < 200:
        return None
    closes = pd.Series([float(c["close"]) for c in closed])
    return float(closes.ewm(span=200, adjust=False).mean().iloc[-1])


def trend_aligned(direction: int, entry: float,
                  ema200: float | None) -> bool:
    if ema200 is None:
        return False
    return entry > ema200 if direction == 1 else entry < ema200


def fetch_symbol(symbol: str, timeframe: str = "60",
                 range_: int = 300) -> list[dict]:
    result = subprocess.run(
        ["node", str(ROOT / "fetch_candles.js"), timeframe,
         str(range_), symbol],
        capture_output=True, text=True, timeout=90, cwd=ROOT)
    if result.returncode != 0:
        raise RuntimeError(
            f"fetch {symbol} failed: {result.stderr.strip()}")
    candles = json.loads(result.stdout)
    candles.sort(key=lambda c: c["time"])
    return candles


def macro_state(now_ts: int,
                fetch_fn=fetch_symbol) -> dict | None:
    """Dollar/yield direction vs their H1 EMA200, None on failure.

    +1 above the EMA200 (rising against gold), -1 below it.
    """
    state = {}
    for name, symbol in MACRO_SYMBOLS.items():
        try:
            candles = fetch_fn(symbol)
        except Exception:
            return None
        closed = [c for c in candles if c["time"] + 3600 <= now_ts]
        ema = ema200_h1(candles, now_ts)
        if ema is None or not closed:
            return None
        state[name] = 1 if float(closed[-1]["close"]) > ema else -1
    return state


def macro_aligned(direction: int, macro: dict | None) -> bool:
    if macro is None:
        return False
    against = 1 if direction == 1 else -1
    return not all(value == against for value in macro.values())


def pattern_state(bars, last_idx: int) -> dict:
    """Cheatsheet pattern events on the signal candle or before."""
    events = detect_patterns(bars)
    found = {"long": [], "short": []}
    for shape, hits in events.items():
        for idx, direction in hits:
            if idx in (last_idx, last_idx - 1):
                key = "long" if direction == 1 else "short"
                if shape not in found[key]:
                    found[key].append(shape)
    return found


def pattern_aligned(direction: int, patterns: dict) -> bool:
    against = "short" if direction == 1 else "long"
    return not patterns[against]


def zone_block(direction: int, entry: float, hourly: list[dict],
               now_ts: int) -> dict | None:
    """Fresh unbroken zone in the way, or None when the path is clear."""
    closed = [c for c in hourly if c["time"] + 3600 <= now_ts]
    if len(closed) < 20:
        return None
    bars = build_bars(closed)
    atr = float(bars["atr_14"].iloc[-1])
    if not atr > 0:
        return None
    width = 0.5 * atr
    kind = 1 if direction == 1 else -1
    recent = closed[-ZONE_MAX_AGE_H1:]
    offset = len(closed) - len(recent)
    highs = [float(c["high"]) for c in closed]
    lows = [float(c["low"]) for c in closed]
    candidates = [(idx, price) for idx, price, swing_kind
                  in swings(highs, lows)
                  if swing_kind == kind and idx >= offset]
    for idx, price in reversed(candidates):
        if direction == 1 and price <= entry:
            continue
        if direction == -1 and price >= entry:
            continue
        broken = any(
            float(c["close"]) > price if direction == 1
            else float(c["close"]) < price
            for c in closed[idx + 1:])
        if broken:
            return None
        distance = abs(price - entry)
        if distance <= width + SL_DISTANCE:
            return {"swing": round(price, 3),
                    "zone_width": round(width, 3),
                    "age_h1": len(closed) - 1 - idx}
        return None
    return None


def _open_families(root: Path, candles: list[dict],
                   today: str) -> set[str]:
    """Families with a setup today that has not exited yet."""
    settled = {row["key"] for row in
               _read_jsonl(root / "trend_outcomes.jsonl")}
    busy = set()
    records = _read_jsonl(root / "trend_setups.jsonl")
    for trade in normalize_trades(records):
        if trade["server_day"] != today or trade["key"] in settled:
            continue
        family = trade["candidate"].rsplit("_", 1)[1]
        if detect_hit(trade, candles,
                      balance(family, root)) is None:
            busy.add(family)
    return busy


def find_setups(candles: list[dict], hourly: list[dict],
                daily: list[dict], now_ts: int, state: dict,
                calendar: dict, root: Path = ROOT,
                macro: dict | None = None,
                ) -> tuple[list[dict], int | None]:
    """Trend-aligned setups on the latest closed M15 candle."""
    closed = [c for c in candles if c["time"] + 900 <= now_ts]
    if not closed:
        return [], None
    last = closed[-1]
    candle_end = last["time"] + 900
    if now_ts - candle_end > 900:
        return [], None
    if state.get("checked") == last["time"]:
        return [], None
    today = datetime.fromtimestamp(now_ts, SERVER_TZ).date()
    candle_day = datetime.fromtimestamp(
        last["time"], SERVER_TZ).date()
    if candle_day != today:
        return [], None
    if blocking_event(calendar, candle_end) is not None:
        return [], int(last["time"])

    ema200 = ema200_h1(hourly, now_ts)
    entry = float(last["close"])
    bars = build_bars(candles)
    patterns = pattern_state(bars, int(
        bars.index[bars["time"] == last["time"]][-1]))
    last_idx = int(bars.index[bars["time"] == last["time"]][-1])
    atr_unit = pd.Series(daily_atr_unit(daily), index=bars.index)
    busy = _open_families(root, candles, str(today))
    found = []
    for family in FAMILIES:
        if family in busy or balance(family, root) <= 0:
            continue
        setups = generate(family, bars, atr_unit, None,
                          TEXTBOOK[family])
        for setup in setups:
            if setup.decision_idx != last_idx:
                continue
            if not trend_aligned(setup.direction, entry, ema200):
                continue
            if not macro_aligned(setup.direction, macro):
                continue
            if not pattern_aligned(setup.direction, patterns):
                continue
            if zone_block(setup.direction, entry, hourly,
                          now_ts) is not None:
                continue
            record = {
                "candidate": f"m15_trend_{family}",
                "family": family,
                "timeframe": "15m_trend",
                "direction": "LONG" if setup.direction == 1
                             else "SHORT",
                "entry_reference": entry,
                "stop_loss": round(
                    entry - setup.direction * SL_DISTANCE, 3),
                "take_profit": round(
                    entry + setup.direction * SL_DISTANCE
                    * FAMILY_RR[family], 3),
                "decision_candle_time": int(last["time"]),
                "evaluated_at": datetime.fromtimestamp(
                    now_ts, timezone.utc).isoformat(),
                "ema200_h1": round(ema200, 3),
                "news_filter": "passed",
                "rules_version": RULES_VERSION,
                "macro": macro,
                "patterns": patterns["long" if setup.direction == 1
                                     else "short"],
            }
            upcoming = next_event(calendar, candle_end)
            if upcoming:
                record["next_event_name"] = upcoming["name"]
                record["next_event_time_utc"] = \
                    upcoming["time_utc"]
            if calendar_stale(calendar, candle_end):
                record["calendar_stale"] = True
            found.append(record)
    return found, int(last["time"])


def format_setup(record: dict, family_balance: float) -> str:
    family = record["family"]
    stats = RECORD[family]
    entry = record["entry_reference"]
    stop_loss, take_profit = (record["stop_loss"],
                              record["take_profit"])
    size = actual_lot(family_balance, SL_DISTANCE)
    gain = abs(take_profit - entry) * size * 100
    loss = SL_DISTANCE * size * 100
    icon = "🟢" if record["direction"] == "LONG" else "🔴"
    pct = loss / family_balance * 100 if family_balance > 0 else 0
    lines = [
        text("compact_title"),
        f"{label(family)} ({num(stats['win_rate_pct'], 1)}%)",
        f"Entry {entry:.2f} · Lot {size:.2f}",
        text("compact_valid"),
        f"{icon} {record['direction']} "
        f"(RR 1:{FAMILY_RR[family]:g})",
        f"TP  {take_profit:.2f}  (+${gain:.2f})",
        f"SL  {stop_loss:.2f}  (-${loss:.2f})",
        f"TF      {text('compact_strategy'):<10} "
        f"{text('compact_win')}  Avg $/trade  "
        f"{text('compact_trades')}",
        f"M15     {family.capitalize():<10} "
        f"{stats['win_rate_pct']:.1f}%   "
        f"{stats['usd_per_trade']:+.3f}      "
        f"{stats['n_trades']}",
        f"⚠️ {text('compact_risk')}: {label(family)} {pct:.0f}% "
        + _t("saldo", "of balance"),
        "⚠️ " + _t("SL tetap 30 pips, risiko $3",
                   "Fixed 30 pip stop loss, 3 USD risk"),
        "⚠️ " + _t("Saringan tren besar EMA200 H1, tidak "
                   "melawan arus",
                   "Big-trend filter EMA200 H1, never against "
                   "the trend"),
        "⚠️ " + _t("Saringan dolar, imbal hasil, pola, zona "
                   "support resistance; belum teruji historis",
                   "Dollar, yield, pattern, and support/resistance "
                   "zone filters; not backtested as a set"),
    ]
    if record.get("patterns"):
        lines.append("⚠️ " + _t(
            "Pola searah: " + ", ".join(record["patterns"]),
            "Same-direction pattern: "
            + ", ".join(record["patterns"])))
    if record.get("next_event_name"):
        lines.append("⚠️ " + _t(
            "Lolos saringan berita, pengumuman berikutnya "
            f"{record['next_event_name']}",
            "Passed the news filter, next release "
            f"{record['next_event_name']}"))
    if record.get("calendar_stale"):
        lines.append(f"⚠️ {text('compact_calendar_stale')}")
    lines += [
        f"⚠️ {text('compact_negative')}",
        "⚠️ " + _t("Belum terbukti menang", "Unproven"),
        f"⚠️ {text('compact_margin')}",
        f"⚠️ {text('compact_footer')}",
    ]
    return "\n".join(lines)


def format_hit(trade: dict, kind: str, both: bool,
               family_balance: float) -> str:
    family = trade["candidate"].rsplit("_", 1)[1]
    if kind == "TP":
        level = trade["take_profit"]
    else:
        _, level = adverse_level(trade, family_balance)
    direction = trade["direction"]
    risk = abs(trade["entry"] - trade["stop_loss"])
    size = actual_lot(family_balance, risk)
    move = direction * (level - trade["entry"])
    result_r = move / risk - COST_PRICE / risk
    dollars = move * size * 100 - COST_PRICE * size * 100
    name = {"TP": _t("take profit", "take profit"),
            "SL": "stop loss",
            "SO": "stop-out"}[kind]
    lines = [
        _t(f"Setup versi {label(family)} kena {name} (paper)",
           f"{label(family)} setup hit {name} (paper)"),
        _t(f"Kandidat: {trade['candidate']} "
           f"{'LONG' if direction == 1 else 'SHORT'}, "
           f"entry {num(trade['entry'])}, {name} {num(level)}",
           f"Candidate: {trade['candidate']} "
           f"{'LONG' if direction == 1 else 'SHORT'}, "
           f"entry {num(trade['entry'])}, {name} {num(level)}"),
        _t(f"Hasil kira-kira: {move / 0.1:+.0f} pips, "
           f"{num(result_r)}R, {signed_money(dollars)}",
           f"Approximate result: {move / 0.1:+.0f} pips, "
           f"{num(result_r)}R, {signed_money(dollars)}"),
    ]
    if both:
        lines.append(text("hit_both"))
    lines.append(_t(
        "Hasil resmi tetap di laporan hasil tren market close.",
        "The official result stays in the trend close report."))
    return "\n".join(lines)


def hit_notices(candles: list[dict], state: dict, now_ts: int,
                root: Path = ROOT) -> list[str]:
    today = str(datetime.fromtimestamp(now_ts, SERVER_TZ).date())
    notified = set(state.get("notified", []))
    settled = {row["key"] for row in
               _read_jsonl(root / "trend_outcomes.jsonl")}
    blocks = []
    records = _read_jsonl(root / "trend_setups.jsonl")
    for trade in normalize_trades(records):
        if trade["server_day"] != today \
                or trade["key"] in notified \
                or trade["key"] in settled:
            continue
        family = trade["candidate"].rsplit("_", 1)[1]
        family_balance = balance(family, root)
        hit = detect_hit(trade, candles, family_balance)
        if hit is None:
            continue
        blocks.append(format_hit(trade, hit[0], hit[1],
                                 family_balance))
        notified.add(trade["key"])
    state["notified"] = sorted(notified)
    return blocks


def settle_record(trade: dict, candles: list[dict], now_ts: int,
                  calendar: dict, family_balance: float,
                  ) -> dict | None:
    """Outcome of one trade, or None while it cannot be judged."""
    day_end = int(datetime.fromisoformat(
        trade["server_day"] + "T23:00")
        .replace(tzinfo=SERVER_TZ).timestamp())
    if now_ts < day_end:
        return None
    start = trade["entry_time"] // 900 * 900
    relevant = sorted(
        (c for c in candles if start <= c["time"] < day_end),
        key=lambda c: c["time"])
    if not relevant:
        return None
    # An open position closes before a high-impact event window,
    # like the news version in the main bot.
    news_cutoff = None
    for event in calendar.get("events", []):
        window = event_window(event)
        if window and trade["entry_time"] < window[0] < day_end:
            news_cutoff = window[0]
            break
    judged = [c for c in relevant
              if news_cutoff is None or c["time"] < news_cutoff]

    direction = trade["direction"]
    risk = abs(trade["entry"] - trade["stop_loss"])
    size = actual_lot(family_balance, risk)
    so_price = stop_out_price(family_balance, size,
                              trade["entry"], direction) \
        if size > 0 else None
    if so_price is not None \
            and abs(so_price - trade["entry"]) < risk:
        adverse_price, adverse_reason = so_price, "stop_out"
    else:
        adverse_price, adverse_reason = trade["stop_loss"], \
            "stop_loss"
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
            exit_price, exit_reason = trade["take_profit"], \
                "take_profit"
            break
    if exit_price is None and news_cutoff is not None and judged:
        exit_price, exit_reason = judged[-1]["close"], \
            "news_event_exit"
    if exit_price is None:
        covers_close = relevant[-1]["time"] >= day_end - 3600
        stale = now_ts > day_end + 3 * 86400
        if not covers_close and not stale \
                and not _early_close(relevant, start, day_end):
            return None
        exit_price, exit_reason = relevant[-1]["close"], \
            "market_close"

    move = direction * (exit_price - trade["entry"])
    pnl = move * size * 100 - COST_PRICE * size * 100
    if size == 0:
        exit_reason, pnl = "version_dead", 0.0
    family = trade["candidate"].rsplit("_", 1)[1]
    return {
        "key": trade["key"],
        "candidate": trade["candidate"],
        "family": family,
        "version": label(family),
        "server_day": trade["server_day"],
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry": trade["entry"],
        "stop_loss": trade["stop_loss"],
        "exit": round(exit_price, 3),
        "exit_reason": exit_reason,
        "entry_time": trade["entry_time"],
        "lot": size,
        "stop_out_price": round(so_price, 3) if so_price else None,
        "pnl_usd": round(pnl, 2),
        "balance_after": round(max(0.0, family_balance + pnl), 2),
        "r": round(move / risk - COST_PRICE / risk, 4),
        "settled_at": datetime.fromtimestamp(
            now_ts, timezone.utc).isoformat(),
    }


def settle(root: Path = ROOT, candles: list[dict] | None = None,
           now: datetime | None = None,
           calendar: dict | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    calendar = calendar if calendar is not None else load_calendar()
    records = _read_jsonl(root / "trend_setups.jsonl")
    outcomes = _read_jsonl(root / "trend_outcomes.jsonl")
    settled_keys = {row["key"] for row in outcomes}
    open_trades = [t for t in normalize_trades(records)
                   if t["key"] not in settled_keys]
    if open_trades:
        candles = candles if candles is not None \
            else fetch("15", 1000)
        balances = {family: balance(family, root)
                    for family in FAMILIES}
        for trade in sorted(open_trades, key=lambda t: (
                t["server_day"], t["entry_time"],
                t["candidate"])):
            family = trade["candidate"].rsplit("_", 1)[1]
            outcome = settle_record(
                trade, candles, now_ts, calendar, balances[family])
            if outcome:
                _append_jsonl(root / "trend_outcomes.jsonl", outcome)
                outcomes.append(outcome)
                settled_keys.add(outcome["key"])
                balances[family] = outcome["balance_after"]

    server_now = now.astimezone(SERVER_TZ)
    close_day = server_now.date()
    if server_now.hour < 23:
        close_day -= timedelta(days=1)
    day = str(close_day)
    pending = sum(1 for t in normalize_trades(records)
                  if t["key"] not in settled_keys
                  and t["server_day"] <= day)
    return format_report(outcomes, day, pending, root)


def format_report(outcomes: list[dict], day: str, pending: int,
                  root: Path = ROOT) -> str:
    today = [o for o in outcomes if o["server_day"] == day]
    lines = [_t("📕 HASIL XAU/USD TREN (paper)",
                "📕 XAU/USD TREND RESULTS (paper)") + f" · {day}"]
    if not today:
        lines.append(text("daily_none"))
    else:
        wins = sum(1 for o in today if o["pnl_usd"] > 0)
        pnl = sum(o["pnl_usd"] for o in today)
        lines.append(text("daily_summary", n=len(today),
                          wins=wins, pnl=signed_money(pnl)))
        lines += ["", f"{text('daily_version'):<16} "
                  f"{text('daily_entry'):>7}  "
                  f"{text('daily_result')}"]
        for outcome in today:
            skull = " 💀" if outcome["exit_reason"] in (
                "stop_out", "version_dead") else ""
            lines.append(
                f"{label(outcome['family']):<16} "
                f"{outcome['entry']:>7.2f}  "
                f"{signed_money(outcome['pnl_usd'])}{skull}")
        if any(o["exit_reason"] in ("stop_out", "version_dead")
               for o in today):
            lines += ["", text("daily_dead")]
    lines += ["", f"{text('daily_version'):<16} "
              f"{text('daily_trade'):>5} {text('daily_win'):>6}  "
              f"{text('daily_result'):<8} "
              f"{text('daily_balance'):<8} "
              f"{text('daily_total'):>5} {text('daily_capital')}"]
    for family in FAMILIES:
        mine = [o for o in outcomes if o["family"] == family]
        rows = [o for o in mine if o["server_day"] == day]
        wins = sum(1 for o in rows if o["pnl_usd"] > 0)
        pnl = sum(o["pnl_usd"] for o in rows)
        family_balance = balance(family, root)
        dead = " 💀" if family_balance <= 0 else ""
        lines.append(
            f"{label(family):<16} {len(rows):>5} {wins:>6}  "
            f"{signed_money(pnl):<8} "
            f"{money(family_balance) + dead:<8} "
            f"{len(mine):>5} {money(capital(family, root))}")
    if pending:
        lines += ["", text("daily_pending", pending=pending)]
    lines += ["", text(
        "daily_totals",
        balance=money(sum(balance(f, root) for f in FAMILIES)),
        capital=money(sum(capital(f, root) for f in FAMILIES))),
        f"⚠️ {text('daily_cost')}",
        text("daily_footer")]
    return "\n".join(lines)


def check(root: Path = ROOT, now: datetime | None = None) -> str:
    revive_dead(root, now)
    now = now or datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    state_path = root / "trend_state.json"
    try:
        state = json.loads(state_path.read_text())
    except (OSError, ValueError):
        state = {}
    candles = fetch("15", 1000)
    hourly = fetch("60", 1000)
    daily = fetch("D", 60)
    macro = macro_state(now_ts)
    if macro is None:
        state["macro_error_at"] = now.isoformat()
    found, checked = find_setups(
        candles, hourly, daily, now_ts, state, load_calendar(),
        root, macro=macro)
    if checked is not None:
        state["checked"] = checked
    blocks = []
    for record in found:
        _append_jsonl(root / "trend_setups.jsonl", record)
        blocks.append(format_setup(
            record, balance(record["family"], root)))
    blocks += hit_notices(candles, state, now_ts, root)
    state_path.write_text(json.dumps(state))
    return MESSAGE_SEPARATOR.join(blocks) if blocks else "NO_SETUP"


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "settle":
        print(settle())
    elif command == "check":
        print(check())
    else:
        print("usage: trend_bot.py [check|settle]",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
