import json
import tempfile
import unittest
from pathlib import Path

from sizing import (current_balance, equivalent_lot, lot_line,
                    version_of)


class EquivalentLotTest(unittest.TestCase):
    def test_example_from_owner(self):
        self.assertAlmostEqual(equivalent_lot(10.0, 20.0), 0.001)

    def test_scales_with_balance(self):
        self.assertAlmostEqual(equivalent_lot(100.0, 20.0), 0.01)
        self.assertAlmostEqual(equivalent_lot(1000.0, 20.0), 0.1)

    def test_line_below_broker_minimum(self):
        line = lot_line(10.0, entry=3650.0, stop_loss=3670.0)
        self.assertIn("Lot setara: 0,001 lot", line)
        self.assertIn("risiko $2,00 dari saldo $10,00", line)
        self.assertIn("di bawah lot minimum broker 0,01", line)

    def test_line_at_broker_minimum_has_no_note(self):
        line = lot_line(100.0, entry=3650.0, stop_loss=3630.0)
        self.assertIn("Lot setara: 0,010 lot", line)
        self.assertNotIn("di bawah lot minimum", line)


class CurrentBalanceTest(unittest.TestCase):
    def test_no_outcomes_file_means_start_balance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outcomes.jsonl"
            self.assertEqual(current_balance("H1", path), 10.0)

    def test_compounds_only_that_version(self):
        rows = [
            {"candidate": "meta_donchian", "server_day": "2026-12-21",
             "entry_time": 1, "r": 1.5},
            {"candidate": "m15_donchian", "server_day": "2026-12-21",
             "entry_time": 2, "r": -1.0},
            {"candidate": "meta_macd", "server_day": "2026-12-22",
             "entry_time": 3, "r": -1.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outcomes.jsonl"
            path.write_text("\n".join(json.dumps(r) for r in rows))
            # H1: 10 * 1.3 * 0.8 = 10.40; M15: 10 * 0.8 = 8.
            self.assertAlmostEqual(current_balance("H1", path), 10.40)
            self.assertAlmostEqual(current_balance("M15", path), 8.0)

    def test_broken_file_falls_back_to_start_balance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outcomes.jsonl"
            path.write_text("not json\n")
            self.assertEqual(current_balance("H1", path), 10.0)


class VersionOfTest(unittest.TestCase):
    def test_candidates_map_to_versions(self):
        self.assertEqual(version_of("meta_donchian"), "H1")
        self.assertEqual(version_of("daily_always_reversion"), "H1")
        self.assertEqual(version_of("m15_news_macd"),
                         "M15-AI + Berita")
        self.assertEqual(version_of("whale_fade_donchian"),
                         "Lawan Paus (H1)")


class MessageLotLineTest(unittest.TestCase):
    def test_daily_bot_message_has_lot_line(self):
        from bot import format_message
        record = {
            "status": "setup", "direction": "SHORT",
            "rules_fired": ["gap_fade_short"],
            "entry_zone": [3648.0, 3652.0], "stop_loss": 3670.0,
            "take_profit": 3620.0, "risk_reward": 1.5,
            "valid_until": "end of server day (23:00 server)",
            "invalidation": "close above stop loss",
            "daily_always": {
                "candidate": "daily_always_reversion",
                "direction": "LONG", "entry": 3650.0,
                "stop_loss": 3630.0, "take_profit": 3680.0},
        }
        text = format_message(record, balance=10.0)
        self.assertEqual(text.count("Lot setara: 0,001 lot"), 2)

    def test_lower_message_has_lot_line(self):
        from lower_bot import format_message
        record = {
            "candidate": "m15_ai_donchian", "timeframe": "15m_ai",
            "direction": "LONG", "entry_reference": 3650.0,
            "stop_loss": 3630.0, "take_profit": 3680.0,
            "model_probability": 0.6,
        }
        text = format_message(record, balance=10.0)
        self.assertIn("Lot setara: 0,001 lot", text)

    def test_whale_message_has_lot_line(self):
        from hourly_bot import format_whale_message
        record = {
            "direction": "SHORT", "entry_reference": 3650.0,
            "stop_loss": 3670.0, "take_profit": 3620.0,
            "cot_report_date": "2026-12-16", "cot_net": 106910,
            "cot_change_4w": 5499, "whale_direction": 1,
        }
        text = format_whale_message(record, balance=10.0)
        self.assertIn("Lot setara: 0,001 lot", text)


class ReportLotTest(unittest.TestCase):
    def test_report_shows_lot_for_todays_trades(self):
        from settle import summarize
        outcomes = [{
            "candidate": "meta_donchian", "server_day": "2026-12-21",
            "direction": "LONG", "entry": 3650.0, "exit": 3680.0,
            "stop_loss": 3630.0, "entry_time": 1, "r": 1.5,
        }]
        text = summarize(outcomes, "2026-12-21")
        self.assertIn("Lot setara hari ini: 0,001 lot", text)

    def test_report_shows_range_when_distances_differ(self):
        from settle import summarize
        outcomes = [
            {"candidate": "m15_donchian", "server_day": "2026-12-21",
             "direction": "LONG", "entry": 3650.0, "exit": 3680.0,
             "stop_loss": 3630.0, "entry_time": 1, "r": 1.5},
            {"candidate": "m15_macd", "server_day": "2026-12-21",
             "direction": "LONG", "entry": 3650.0, "exit": 3640.0,
             "stop_loss": 3640.0, "entry_time": 2, "r": -1.0},
        ]
        text = summarize(outcomes, "2026-12-21")
        # First at balance 10, SL 20: 0,001. Second at 13, SL 10:
        # 0,0026.
        self.assertIn("Lot setara hari ini: 0,001-0,0026 lot", text)

    def test_report_without_trades_has_no_lot_line(self):
        from settle import summarize
        text = summarize([], "2026-12-21")
        self.assertNotIn("Lot setara hari ini", text)


if __name__ == "__main__":
    unittest.main()
