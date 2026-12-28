import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import settle
from settle import normalize_trades, portfolio, settle_trade, summarize

SERVER = ZoneInfo("Europe/Bucharest")


def ts(day, hour):
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:00")
               .replace(tzinfo=SERVER).timestamp())


def candle(day, hour, high, low, close):
    return {"time": ts(day, hour), "open": close, "high": high,
            "low": low, "close": close, "volume": 1}


def trade(direction=1, entry=100.0, sl=90.0, tp=115.0):
    return {"key": "x:2026-12-21", "candidate": "x",
            "direction": direction, "entry": entry, "stop_loss": sl,
            "take_profit": tp, "entry_time": ts("2026-12-21", 15),
            "server_day": "2026-12-21"}


AFTER_CLOSE = ts("2026-12-21", 23) + 300


class SettleTradeTest(unittest.TestCase):
    def test_long_take_profit(self):
        out = settle_trade(trade(), [candle("2026-12-21", 16, 116, 99, 110)],
                           AFTER_CLOSE)
        self.assertEqual(out["exit_reason"], "take_profit")
        self.assertAlmostEqual(out["r"], 1.5 - 0.3 / 10)
        self.assertEqual(out["lot"], 0.01)
        self.assertAlmostEqual(out["pnl_usd"], 14.70)
        self.assertAlmostEqual(out["balance_after"], 24.70)

    def test_short_stop_out_before_stop_loss(self):
        # $10 balance at 0.01 lot: equity is gone $9.70 adverse,
        # before the $10 stop loss distance.
        out = settle_trade(
            trade(direction=-1, sl=110.0, tp=85.0),
            [candle("2026-12-21", 16, 111, 99, 105)], AFTER_CLOSE)
        self.assertEqual(out["exit_reason"], "stop_out")
        self.assertAlmostEqual(out["exit"], 109.7)
        self.assertAlmostEqual(out["pnl_usd"], -10.0)
        self.assertAlmostEqual(out["balance_after"], 0.0)

    def test_stop_loss_when_balance_covers_it(self):
        out = settle_trade(
            trade(direction=-1, sl=105.25, tp=92.125),
            [candle("2026-12-21", 16, 106, 99, 105)], AFTER_CLOSE)
        self.assertEqual(out["exit_reason"], "stop_loss")
        self.assertAlmostEqual(out["pnl_usd"], -5.55)

    def test_both_hit_same_candle_counts_stop_first(self):
        out = settle_trade(trade(), [candle("2026-12-21", 16, 120, 80, 100)],
                           AFTER_CLOSE)
        self.assertEqual(out["exit_reason"], "stop_out")

    def test_no_hit_exits_at_day_close(self):
        candles = [candle("2026-12-21", h, 105, 95, 102)
                   for h in range(15, 23)]
        out = settle_trade(trade(), candles, AFTER_CLOSE)
        self.assertEqual(out["exit_reason"], "market_close")
        self.assertAlmostEqual(out["r"], 0.2 - 0.3 / 10)

    def test_not_settled_before_market_close(self):
        out = settle_trade(trade(), [candle("2026-12-21", 16, 116, 99, 110)],
                           ts("2026-12-21", 20))
        self.assertIsNone(out)

    def test_incomplete_candles_stay_pending(self):
        out = settle_trade(trade(), [candle("2026-12-21", 16, 105, 95, 102)],
                           AFTER_CLOSE)
        self.assertIsNone(out)

    def test_early_close_settles_at_last_candle(self):
        # Christmas Eve: market closes 20:45 server, so 15m candles
        # stop at 20:30 and none follow. The Friday 04:05 WIB report
        # (23:05 server) must already count the trade.
        christmas_eve = {**trade(), "key": "x:2026-12-24",
                         "entry_time": ts("2026-12-24", 15),
                         "server_day": "2026-12-24"}
        candles = [{"time": ts("2026-12-24", 15) + 900 * i,
                    "open": 102, "high": 105, "low": 95, "close": 102,
                    "volume": 1} for i in range(23)]  # 15:00..20:30
        out = settle_trade(christmas_eve, candles,
                           ts("2026-12-24", 23) + 300)
        self.assertIsNotNone(out)
        self.assertEqual(out["exit_reason"], "market_close")
        self.assertEqual(out["exit"], 102)

    def test_early_close_with_coverage_gap_stays_pending(self):
        # Same last candle, but hours of candles are missing before
        # it: that is incomplete data, not proof of an early close.
        christmas_eve = {**trade(), "key": "x:2026-12-24",
                         "entry_time": ts("2026-12-24", 15),
                         "server_day": "2026-12-24"}
        times = [ts("2026-12-24", 15) + 900 * i for i in range(9)]
        times += [ts("2026-12-24", 19) + 900 * i for i in range(7)]
        candles = [{"time": t, "open": 102, "high": 105, "low": 95,
                    "close": 102, "volume": 1} for t in times]
        out = settle_trade(christmas_eve, candles,
                           ts("2026-12-24", 23) + 300)
        self.assertIsNone(out)


class NormalizeTest(unittest.TestCase):
    def test_daily_and_hourly_records_dedupe(self):
        daily = {
            "status": "setup", "direction": "SHORT",
            "rules_fired": ["gap_fade_short"],
            "decision_day_server": "2026-12-21",
            "decision_candle": {"time": ts("2026-12-21", 14)},
            "entry_zone": [99.0, 101.0], "stop_loss": 110.0,
            "take_profit": 85.0,
            "daily_always": {"candidate": "daily_always_reversion",
                             "direction": "LONG", "entry": 100.0,
                             "stop_loss": 90.0, "take_profit": 115.0},
        }
        hourly = {"candidate": "meta_pooled", "direction": "LONG",
                  "entry_reference": 100.0, "stop_loss": 90.0,
                  "take_profit": 115.0,
                  "evaluated_at": "2026-12-21T18:07:00+00:00"}
        trades = normalize_trades([daily, daily, hourly])
        self.assertEqual([t["candidate"] for t in trades],
                         ["gap_fade_short", "daily_always_reversion",
                          "meta_pooled"])
        self.assertEqual(trades[0]["entry"], 100.0)
        self.assertEqual(trades[0]["direction"], -1)

    def test_record_evaluated_after_its_day_is_not_a_trade(self):
        # A backdated test evaluation must not enter the statistics:
        # nobody could have taken that trade.
        record = {
            "status": "no_setup", "rules_fired": [],
            "decision_day_server": "2026-12-18",
            "decision_candle": {"time": ts("2026-12-18", 14)},
            "evaluated_at": "2026-12-20T21:36:32+00:00",
            "daily_always": {"candidate": "daily_always_reversion",
                             "direction": "SHORT", "entry": 3655.97,
                             "stop_loss": 3706.64,
                             "take_profit": 3579.96},
        }
        self.assertEqual(normalize_trades([record]), [])

    def test_m15_setups_in_same_hour_are_separate_trades(self):
        base = {"candidate": "m15_donchian", "timeframe": "15m",
                "direction": "LONG", "entry_reference": 100.0,
                "stop_loss": 90.0, "take_profit": 115.0,
                "evaluated_at": "2026-12-21T10:17:00+00:00"}
        first = dict(base, decision_candle_time=ts("2026-12-21", 12))
        second = dict(base, decision_candle_time=ts("2026-12-21", 12)
                      + 900)
        trades = normalize_trades([first, second, first])
        self.assertEqual(len(trades), 2)


def outcome(candidate, day, r, direction="LONG", entry=100.0,
            exit_price=110.0, entry_time=0):
    return {"candidate": candidate, "server_day": day, "r": r,
            "direction": direction, "entry": entry, "exit": exit_price,
            "entry_time": entry_time}


class PortfolioTest(unittest.TestCase):
    def test_ten_dollars_risks_twenty_percent_per_trade(self):
        # Win 1.46R then lose 1.04R at 20% risk: 10 -> 12.92 -> 10.23.
        outcomes = [outcome("a", "2026-12-21", 1.46, entry_time=1),
                    outcome("a", "2026-12-21", -1.04, entry_time=2)]
        equity, _ = portfolio(outcomes)
        self.assertAlmostEqual(equity, 10 * 1.292 * (1 - 0.208),
                               places=6)


class SummarizeTest(unittest.TestCase):
    def test_counts_wins_and_losses_per_version(self):
        outcomes = [
            outcome("meta_pooled", "2026-12-21", 1.46,
                    exit_price=115.0, entry_time=1),
            outcome("meta_pooled", "2026-12-21", -1.04,
                    direction="SHORT", exit_price=110.0, entry_time=2),
            outcome("m15_donchian", "2026-12-21", -1.04,
                    exit_price=90.0, entry_time=3),
            outcome("m15_ai_donchian", "2026-12-21", 1.46,
                    exit_price=115.0, entry_time=4),
        ]
        real = settle.load_deposits
        settle.load_deposits = lambda version: []
        try:
            text = summarize(outcomes, "2026-12-21", pending=1)
        finally:
            settle.load_deposits = real
        self.assertIn("H1", text)
        self.assertIn("won 1 (50%), lost 1", text)
        # H1 pips today: long +15.0 price = +150, short -10.0 = -100.
        self.assertIn("+50", text)
        # H1 balance: 10 -> 12.92 -> 10.23. M15: 10 -> 7.92.
        # M30 has no trades and stays at 10.
        self.assertIn("M15", text)
        self.assertIn("$7.92", text)
        self.assertIn("M30", text)
        self.assertIn("$10.00", text)
        # AI versions keep separate balances: M15-AI 10 -> 12.92,
        # M30-AI has no trades and stays at 10.
        self.assertIn("M15-AI", text)
        self.assertIn("$12.92", text)
        self.assertIn("M30-AI", text)
        self.assertIn("1 trades cannot be judged yet", text)


if __name__ == "__main__":
    unittest.main()
