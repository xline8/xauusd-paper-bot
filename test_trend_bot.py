import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import trend_bot

SERVER = ZoneInfo("Europe/Bucharest")
# Monday 2026-12-28 15:00 server time.
NOW = datetime(2026, 12, 28, 15, 2, tzinfo=SERVER)
NOW_TS = int(NOW.timestamp())


def candles(count, step, end_time, price=3600.0, drift=0.0):
    rows = []
    for i in range(count):
        close = price + drift * i
        rows.append({
            "time": end_time - step * (count - i),
            "open": close, "high": close + 0.5,
            "low": close - 0.5, "close": close, "volume": 1.0,
        })
    return rows


def daily():
    return candles(60, 86400, NOW_TS - 86400, price=3600.0)


class TrendFilterTest(unittest.TestCase):
    def test_long_only_above_ema200(self):
        self.assertTrue(trend_bot.trend_aligned(1, 3601.0, 3600.0))
        self.assertFalse(trend_bot.trend_aligned(1, 3599.0, 3600.0))
        self.assertTrue(trend_bot.trend_aligned(-1, 3599.0, 3600.0))
        self.assertFalse(trend_bot.trend_aligned(-1, 3601.0, 3600.0))
        self.assertFalse(trend_bot.trend_aligned(1, 3601.0, None))

    def test_ema200_uses_closed_hourly_candles(self):
        hourly = candles(300, 3600, NOW_TS - 3600, price=3500.0,
                         drift=0.5)
        ema = trend_bot.ema200_h1(hourly, NOW_TS)
        self.assertIsNotNone(ema)
        self.assertLess(ema, hourly[-1]["close"])
        self.assertIsNone(
            trend_bot.ema200_h1(hourly[:100], NOW_TS))


class BalanceTest(unittest.TestCase):
    def test_auto_revive_dead_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trend_outcomes.jsonl").write_text(json.dumps({
                "family": "macd", "entry_time": 1,
                "pnl_usd": -10.0}) + "\n")
            self.assertEqual(trend_bot.balance("macd", root), 0.0)
            self.assertEqual(trend_bot.revive_dead(root), ["macd"])
            self.assertEqual(trend_bot.balance("macd", root), 10.0)
            self.assertEqual(trend_bot.capital("macd", root), 20.0)
            self.assertEqual(trend_bot.revive_dead(root), [])


class SetupTest(unittest.TestCase):
    def test_setup_levels_are_30_pip_stop(self):
        record = {
            "family": "macd", "direction": "LONG",
            "entry_reference": 3600.0, "stop_loss": 3597.0,
            "take_profit": 3604.5,
        }
        text = trend_bot.format_setup(record, 10.0)
        self.assertIn("SL  3597.00  (-$3.00)", text)
        self.assertIn("TP  3604.50  (+$4.50)", text)
        self.assertIn("40.6%", text)
        self.assertIn("1039", text)

    def test_one_open_setup_per_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = {
                "candidate": "m15_trend_macd", "family": "macd",
                "direction": "LONG", "entry_reference": 3600.0,
                "stop_loss": 3597.0, "take_profit": 3604.5,
                "decision_candle_time": NOW_TS - 3600,
                "evaluated_at": datetime.fromtimestamp(
                    NOW_TS - 2700, timezone.utc).isoformat(),
            }
            (root / "trend_setups.jsonl").write_text(
                json.dumps(record) + "\n")
            flat = candles(20, 900, NOW_TS, price=3600.0)
            busy = trend_bot._open_families(
                root, flat, "2026-12-28")
            self.assertEqual(busy, {"macd"})

    def test_news_window_blocks_entries(self):
        calendar = {"coverage_until": "2027-06-01T00:00:00+00:00",
                    "events": [{
                        "name": "CPI", "class": "release",
                        "time_utc": datetime.fromtimestamp(
                            NOW_TS, timezone.utc).isoformat(),
                    }]}
        m15 = candles(300, 900, NOW_TS - 900, price=3600.0)
        hourly = candles(300, 3600, NOW_TS - 3600, price=3500.0,
                         drift=0.5)
        found, checked = trend_bot.find_setups(
            m15, hourly, daily(), NOW_TS, {}, calendar,
            root=Path(tempfile.mkdtemp()))
        self.assertEqual(found, [])
        self.assertIsNotNone(checked)


class SettleTest(unittest.TestCase):
    def _trade(self):
        return {
            "key": "m15_trend_macd:1",
            "candidate": "m15_trend_macd", "direction": 1,
            "entry": 3600.0, "stop_loss": 3597.0,
            "take_profit": 3604.5,
            "entry_time": int(datetime(
                2026, 12, 28, 14, 0, tzinfo=SERVER).timestamp()),
            "server_day": "2026-12-28",
        }

    def test_both_touch_counts_adverse(self):
        trade = self._trade()
        rows = [{
            "time": trade["entry_time"], "open": 3600.0,
            "high": 3605.0, "low": 3597.0, "close": 3600.0,
            "volume": 1.0,
        }]
        after_close = int(datetime(
            2026, 12, 28, 23, 5, tzinfo=SERVER).timestamp())
        outcome = trend_bot.settle_record(
            trade, rows, after_close,
            {"coverage_until": None, "events": []}, 10.0)
        self.assertEqual(outcome["exit_reason"], "stop_loss")
        self.assertEqual(outcome["pnl_usd"], -3.3)

    def test_take_profit_pnl_after_costs(self):
        trade = self._trade()
        rows = [{
            "time": trade["entry_time"], "open": 3600.0,
            "high": 3605.0, "low": 3599.0, "close": 3604.0,
            "volume": 1.0,
        }]
        after_close = int(datetime(
            2026, 12, 28, 23, 5, tzinfo=SERVER).timestamp())
        outcome = trend_bot.settle_record(
            trade, rows, after_close,
            {"coverage_until": None, "events": []}, 10.0)
        self.assertEqual(outcome["exit_reason"], "take_profit")
        self.assertEqual(outcome["pnl_usd"], 4.2)
        self.assertEqual(outcome["balance_after"], 14.2)

    def test_hit_notice_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = {
                "candidate": "m15_trend_macd", "family": "macd",
                "direction": "LONG", "entry_reference": 3600.0,
                "stop_loss": 3597.0, "take_profit": 3604.5,
                "decision_candle_time": NOW_TS - 3600,
                "evaluated_at": datetime.fromtimestamp(
                    NOW_TS - 2700, timezone.utc).isoformat(),
            }
            (root / "trend_setups.jsonl").write_text(
                json.dumps(record) + "\n")
            rows = candles(10, 900, NOW_TS, price=3605.0)
            state = {}
            first = trend_bot.hit_notices(rows, state, NOW_TS, root)
            second = trend_bot.hit_notices(rows, state, NOW_TS, root)
            self.assertEqual(len(first), 1)
            self.assertEqual(second, [])

class MergedFilterTest(unittest.TestCase):
    def test_macro_both_against_blocks(self):
        both_up = {"dollar": 1, "yield_10y": 1}
        both_down = {"dollar": -1, "yield_10y": -1}
        mixed = {"dollar": 1, "yield_10y": -1}
        self.assertFalse(trend_bot.macro_aligned(1, both_up))
        self.assertTrue(trend_bot.macro_aligned(-1, both_up))
        self.assertFalse(trend_bot.macro_aligned(-1, both_down))
        self.assertTrue(trend_bot.macro_aligned(1, mixed))
        self.assertFalse(trend_bot.macro_aligned(1, None))

    def test_macro_data_failure_blocks(self):
        def broken(symbol):
            raise RuntimeError("no data")
        self.assertIsNone(
            trend_bot.macro_state(NOW_TS, fetch_fn=broken))
        short = lambda symbol: candles(  # noqa: E731
            50, 3600, NOW_TS - 3600, price=100.0)
        self.assertIsNone(
            trend_bot.macro_state(NOW_TS, fetch_fn=short))

    def test_macro_state_reads_ema200_position(self):
        rising = lambda symbol: candles(  # noqa: E731
            300, 3600, NOW_TS - 3600, price=100.0, drift=0.1)
        state = trend_bot.macro_state(NOW_TS, fetch_fn=rising)
        self.assertEqual(state, {"dollar": 1, "yield_10y": 1})

    def test_pattern_against_direction_blocks(self):
        patterns = {"long": [], "short": ["double_top"]}
        self.assertFalse(trend_bot.pattern_aligned(1, patterns))
        self.assertTrue(trend_bot.pattern_aligned(-1, patterns))
        self.assertTrue(trend_bot.pattern_aligned(
            1, {"long": ["double_bottom"], "short": []}))

    def test_zone_blocks_long_under_fresh_resistance(self):
        hourly = candles(300, 3600, NOW_TS - 3600, price=3600.0)
        hourly[-5] = {**hourly[-5], "high": 3603.0}
        block = trend_bot.zone_block(1, 3600.0, hourly, NOW_TS)
        self.assertIsNotNone(block)
        self.assertEqual(block["swing"], 3603.0)
        self.assertIsNone(
            trend_bot.zone_block(1, 3580.0, hourly, NOW_TS))

    def test_zone_blocks_short_above_fresh_support(self):
        hourly = candles(300, 3600, NOW_TS - 3600, price=3600.0)
        hourly[-5] = {**hourly[-5], "low": 3597.0}
        block = trend_bot.zone_block(-1, 3600.0, hourly, NOW_TS)
        self.assertIsNotNone(block)
        self.assertEqual(block["swing"], 3597.0)
        self.assertIsNone(
            trend_bot.zone_block(-1, 3620.0, hourly, NOW_TS))

    def test_setup_message_names_pattern_and_untested_filters(self):
        record = {
            "family": "macd", "direction": "LONG",
            "entry_reference": 3600.0, "stop_loss": 3597.0,
            "take_profit": 3604.5,
            "patterns": ["double_bottom"],
        }
        text = trend_bot.format_setup(record, 10.0)
        self.assertIn("double_bottom", text)


if __name__ == "__main__":
    unittest.main()
