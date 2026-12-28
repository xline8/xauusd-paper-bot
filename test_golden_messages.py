"""Golden messages: exact wording in both languages.

Fixtures were captured from the pre-refactor code on each branch
(Indonesian on main, English on public). Any wording change must
update the fixture in the same commit, on purpose.
"""

import json
from pathlib import Path

import bot
import hit_check
import hourly_bot
import loss_review
import lower_bot
import messages
import settle
import sizing

ROOT = Path(__file__).resolve().parent


def _lang() -> str:
    try:
        import messages
        return messages.LANG
    except ImportError:
        return "id" if "M15-AI + Berita" in sizing.VERSIONS else "en"


def _review(category: str, **over) -> dict:
    review = {
        "key": f"k-{category}", "candidate": "m15_donchian",
        "version": sizing.VERSIONS[5], "server_day": "2026-12-21",
        "direction": "LONG", "entry": 3650.0, "exit": 3644.75,
        "exit_reason": "stop_loss", "entry_time": 1_700_000_000,
        "pnl_usd": -5.55, "category": category, "mfe_pips": 30,
        "target_pips": 79, "minutes_to_exit": 45,
        "tp_after_exit": False, "day_move_pips": -120,
    }
    review.update(over)
    return review


def build_cases() -> dict[str, str]:
    cases = {}
    daily = {"candidate": "daily_always_reversion",
             "direction": "LONG", "entry": 3650.0,
             "stop_loss": 3644.75, "take_profit": 3657.875}
    cases["bot_stale"] = bot.format_message(
        {"status": "stale_decision_candle",
         "decision_day_server": "2026-12-25"}, balance=10.0)
    cases["bot_no_setup_daily"] = bot.format_message(
        {"status": "no_setup", "decision_day_server": "2026-12-21",
         "daily_always": daily}, balance=10.0)
    setup = {"status": "setup", "direction": "SHORT",
             "rules_fired": ["gap_fade_short"],
             "entry_zone": [3649.5, 3650.5], "stop_loss": 3655.25,
             "take_profit": 3642.125, "risk_reward": 1.5,
             "valid_until": "end of server day (23:00 server)",
             "invalidation": "close above stop loss",
             "daily_always": {**daily, "direction": "SHORT",
                              "stop_loss": 3655.25,
                              "take_profit": 3642.125}}
    cases["bot_setup_daily"] = bot.format_message(setup, balance=10.0)
    cases["bot_setup_two_rules"] = bot.format_message(
        {**setup, "daily_always": None,
         "rules_fired": ["gap_fade_short", "weak_candle_short"]},
        balance=250.0)

    whale = {"direction": "SHORT", "whale_direction": 1,
             "cot_report_date": "2026-12-15", "cot_net": 106000,
             "cot_change_4w": 4200, "entry_reference": 3650.0,
             "stop_loss": 3655.25, "take_profit": 3642.125}
    cases["whale_long_crowd"] = hourly_bot.format_whale_message(
        whale, balance=10.0)
    cases["whale_short_crowd"] = hourly_bot.format_whale_message(
        {**whale, "direction": "LONG", "whale_direction": -1,
         "cot_net": -88000, "cot_change_4w": -3100,
         "stop_loss": 3644.75, "take_profit": 3657.875},
        balance=1000.0)

    lower = {"candidate": "m15_donchian", "timeframe": "15m",
             "direction": "LONG", "entry_reference": 3650.0,
             "stop_loss": 3644.75, "take_profit": 3657.875}
    cases["lower_raw"] = lower_bot.format_message(lower, balance=10.0)
    grouped = []
    for cand, direction in (("m15_donchian", "SHORT"),
                            ("m30_macd", "SHORT"),
                            ("m15_bollinger", "LONG")):
        grouped.append(lower_bot._item(
            {"candidate": cand, "direction": direction,
             "entry_reference": 3583.93,
             "stop_loss": 3589.18 if direction == "SHORT"
             else 3578.68,
             "take_profit": 3576.05 if direction == "SHORT"
             else 3589.18},
            balance=13.13 if cand.startswith("m15") else 9.91))
    cases["lower_grouped"] = messages.render_lower_messages(grouped)
    cases["lower_ai"] = lower_bot.format_message(
        {**lower, "candidate": "m15_ai_donchian",
         "timeframe": "15m_ai", "model_probability": 0.62},
        balance=10.0)
    news = {**lower, "candidate": "m15_news_donchian",
            "timeframe": "15m_news", "model_probability": 0.62,
            "news_filter": "passed",
            "next_event_name": "US CPI",
            "next_event_time_utc": "2026-12-22T13:30:00+00:00"}
    cases["lower_news_event"] = lower_bot.format_message(
        news, balance=10.0)
    cases["lower_news_stale"] = lower_bot.format_message(
        {**news, "next_event_name": None, "calendar_stale": True},
        balance=10.0)

    cases["lot_line_min_lot"] = messages.lot_line(
        10.0, 3650.0, 3655.25, -1)
    cases["lot_line_covered"] = messages.lot_line(
        1000.0, 3650.0, 3630.0, -1)

    trade = {"candidate": "m15_donchian", "direction": 1,
             "entry": 3650.0, "stop_loss": 3644.75,
             "take_profit": 3657.875, "entry_time": 1_700_000_000}
    cases["hit_tp"] = hit_check.format_hit(trade, "TP", False, 10.0)
    cases["hit_sl"] = hit_check.format_hit(trade, "SL", False, 10.0)
    cases["hit_stop_out"] = hit_check.format_hit(
        trade, "SO", False, 4.0)
    cases["hit_both"] = hit_check.format_hit(trade, "SL", True, 10.0)

    real_deposits = settle.load_deposits
    settle.load_deposits = lambda version: []
    try:
        cases["settle_empty"] = settle.summarize([], "2026-12-21")
        outcomes = [
            {"candidate": "meta_donchian", "server_day": "2026-12-21",
             "entry_time": 1, "entry": 3650.0, "exit": 3644.75,
             "direction": "LONG", "pnl_usd": -10.0, "r": -1.0,
             "lot": 0.01},
            {"candidate": "m15_donchian", "server_day": "2026-12-21",
             "entry_time": 2, "entry": 3650.0, "exit": 3657.875,
             "direction": "LONG", "pnl_usd": 7.58, "r": 1.44,
             "lot": 0.01},
            {"candidate": "m15_macd", "server_day": "2026-12-21",
             "entry_time": 3, "entry": 3650.0, "exit": 3650.0,
             "direction": "SHORT", "pnl_usd": 0.0, "r": 0.0,
             "lot": 0.02},
            {"candidate": "m15_news_donchian",
             "server_day": "2026-12-20", "entry_time": 4,
             "entry": 3640.0, "exit": 3634.75, "direction": "LONG",
             "pnl_usd": -5.55, "r": -1.06, "lot": 0.01},
        ]
        cases["settle_day"] = settle.summarize(
            outcomes, "2026-12-21", pending=2)
    finally:
        settle.load_deposits = real_deposits

    cases["loss_empty"] = loss_review.format_reviews([], [])
    for category in ("stop_out", "false_stop", "near_tp_reversal",
                     "gave_back", "wrong_direction_against_day",
                     "wrong_direction", "no_follow_through",
                     "news_exit", "reversal"):
        review = _review(category)
        if category in ("wrong_direction", "reversal"):
            review.update(mfe_pips=2, minutes_to_exit=5)
        cases[f"loss_{category}"] = loss_review.format_reviews(
            [review], [review])
    history = []
    for i in range(20):
        history.append(_review(
            "false_stop" if i < 12 else "wrong_direction",
            key=f"h{i}", entry_time=1_700_000_000 + i * 900,
            entry=3650.0 + i))
    week = [history[0], {**history[0], "key": "dup",
                         "candidate": "m30_donchian",
                         "version": "M30"}]
    cases["loss_grouped_threshold"] = loss_review.format_reviews(
        week, history)

    if hasattr(messages, "render_hourly_meta"):
        cases["hourly_meta"] = messages.render_hourly_meta(
            "meta_donchian", "donchian_breakout", 0.62, 3650.0,
            3644.75, 3657.875, 10.0, 1, "donchian")
        cases["hourly_meta_bollinger"] = messages.render_hourly_meta(
            "meta_bollinger", "bollinger_reversion", 0.57, 3650.0,
            3655.25, 3644.75, 1000.0, -1, "bollinger")
    if hasattr(messages, "render_hit_report"):
        cases["hit_report"] = messages.render_hit_report(
            [cases["hit_tp"], cases["hit_sl"]])
    if hasattr(messages, "render_loss_midweek"):
        cases["loss_midweek"] = messages.render_loss_midweek()
    return cases


def test_golden_messages():
    fixture = json.loads(
        (ROOT / f"golden_{_lang()}.json").read_text())
    cases = build_cases()
    assert cases.keys() == fixture.keys()
    for name, text in cases.items():
        assert text == fixture[name], name
