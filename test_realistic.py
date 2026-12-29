import unittest

from messages import lot_line
from sizing import (COST_PRICE, FIXED_SL_DISTANCE, actual_lot,
                    fixed_levels, stop_out_price)


class ActualLotTest(unittest.TestCase):
    def test_minimum_lot_at_ten_dollars(self):
        self.assertEqual(actual_lot(10.0, 50.09), 0.01)
        self.assertEqual(actual_lot(10.0, FIXED_SL_DISTANCE), 0.01)

    def test_rounds_down_to_broker_step(self):
        # Equivalent lot 0.019 -> 0.01, never rounded up.
        self.assertEqual(actual_lot(95.0, 10.0), 0.01)
        self.assertEqual(actual_lot(100.0, 10.0), 0.02)
        self.assertEqual(actual_lot(1000.0, 20.0), 0.10)

    def test_dead_balance_gets_no_lot(self):
        self.assertEqual(actual_lot(0.0, 5.25), 0.0)


class StopOutTest(unittest.TestCase):
    def test_todays_open_short_setup(self):
        # $10 balance, 0.01 lot: equity hits zero after a $9.70
        # adverse move once the $0.30 round-trip cost is counted.
        price = stop_out_price(10.0, 0.01, 3659.06, -1)
        self.assertAlmostEqual(price, 3668.76)

    def test_long_stop_out_below_entry(self):
        self.assertAlmostEqual(
            stop_out_price(10.0, 0.01, 3659.06, 1), 3649.36)

    def test_cost_is_realistic_spread_plus_slippage(self):
        self.assertEqual(COST_PRICE, 0.30)


class FixedLevelsTest(unittest.TestCase):
    def test_fixed_sl_is_52_5_pips(self):
        self.assertEqual(FIXED_SL_DISTANCE, 5.25)

    def test_donchian_rr_one_point_five(self):
        sl, tp = fixed_levels(3650.0, 1, "donchian")
        self.assertAlmostEqual(sl, 3644.75)
        self.assertAlmostEqual(tp, 3657.875)

    def test_bollinger_rr_one(self):
        sl, tp = fixed_levels(3650.0, -1, "bollinger")
        self.assertAlmostEqual(sl, 3655.25)
        self.assertAlmostEqual(tp, 3644.75)


class LotLineTest(unittest.TestCase):
    def test_line_states_real_risk_and_stop_out(self):
        line = lot_line(10.0, 3659.06, 3709.15, -1)
        self.assertIn("Lot: 0.01 lot", line)
        self.assertIn("risk to stop loss $50.09", line)
        self.assertIn("501% of balance", line)
        self.assertIn("3668.76", line)

    def test_fixed_sl_reached_before_stop_out(self):
        line = lot_line(10.0, 3650.0, 3655.25, -1)
        self.assertIn("risk to stop loss $5.25", line)
        self.assertIn("53% of balance", line)
        self.assertIn("stop loss is reached before the balance runs out", line)


class MessageHonestyTest(unittest.TestCase):
    def test_lower_message_drops_atr_backtest_stats(self):
        from lower_bot import format_message
        record = {
            "candidate": "m15_macd", "timeframe": "15m",
            "direction": "SHORT", "entry_reference": 3650.0,
            "stop_loss": 3655.25, "take_profit": 3642.125,
        }
        text = format_message(record, balance=10.0)
        self.assertIn("Fixed 52.5 pip stop loss", text)
        self.assertIn("41.8%", text)
        self.assertIn("4610", text)
        self.assertNotIn("44.9%", text)
        ai = {**record, "candidate": "m15_ai_macd",
              "timeframe": "15m_ai", "model_probability": 0.6}
        ai_text = format_message(ai, balance=10.0)
        self.assertIn("No fixed-stop backtest yet", ai_text)
        self.assertIn("Lot 0.01", text)


if __name__ == "__main__":
    unittest.main()


class DeadVersionTest(unittest.TestCase):
    def test_stop_out_outcome_kills_version(self):
        import json
        import tempfile
        from pathlib import Path

        from sizing import current_balance, is_dead
        rows = [{"candidate": "m15_macd", "server_day": "2026-12-21",
                 "entry_time": 1, "r": -0.2, "pnl_usd": -10.0}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outcomes.jsonl"
            path.write_text("\n".join(json.dumps(r) for r in rows))
            self.assertEqual(current_balance("M15", path), 0.0)
            self.assertTrue(is_dead("M15", path))
            self.assertFalse(is_dead("M30", path))

    def test_float_residue_still_counts_as_dead(self):
        import json
        import tempfile
        from pathlib import Path

        from sizing import current_balance, is_dead
        rows = [
            {"candidate": "m15_macd", "server_day": "2026-12-28",
             "entry_time": 1, "r": 0.1, "pnl_usd": 0.1},
            {"candidate": "m15_macd", "server_day": "2026-12-28",
             "entry_time": 2, "r": 0.2, "pnl_usd": 0.2},
            {"candidate": "m15_macd", "server_day": "2026-12-28",
             "entry_time": 3, "r": -1.0, "pnl_usd": -10.3},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outcomes.jsonl"
            path.write_text("\n".join(json.dumps(r) for r in rows))
            self.assertEqual(current_balance("M15", path), 0.0)
            self.assertTrue(is_dead("M15", path))

    def test_report_shows_dead_status_and_dollar_pnl(self):
        from settle import summarize
        outcomes = [{
            "candidate": "m15_macd", "server_day": "2026-12-21",
            "direction": "SHORT", "entry": 3659.06, "exit": 3668.76,
            "stop_loss": 3709.15, "entry_time": 1, "r": -0.2,
            "lot": 0.01, "pnl_usd": -10.0,
            "exit_reason": "stop_out",
        }]
        text = summarize(outcomes, "2026-12-21")
        self.assertIn("0.01", text)
        self.assertIn("-$10.00", text)
        self.assertIn("💀", text)
        self.assertIn("Spread 0.20", text)
