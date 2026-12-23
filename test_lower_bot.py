import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import lower_bot
from lower_bot import ai_record, check_timeframe, format_message, m30_due

SERVER = ZoneInfo("Europe/Bucharest")


def ts(day, hour, minute=0):
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:{minute:02d}")
               .replace(tzinfo=SERVER).timestamp())


def flat_candles(end_time, count=300, step=900):
    return [{"time": end_time - step * (count - i), "open": 100.0,
             "high": 100.5, "low": 99.5, "close": 100.0, "volume": 1}
            for i in range(count)]


DAILY = [{"time": ts("2026-12-18", 1) - 86400 * i, "open": 100.0,
          "high": 110.0, "low": 90.0, "close": 100.0, "volume": 1}
         for i in range(30, 0, -1)]


class LowerBotTest(unittest.TestCase):
    def test_m30_only_checked_after_30m_close(self):
        self.assertTrue(m30_due(2))
        self.assertFalse(m30_due(17))
        self.assertTrue(m30_due(32))
        self.assertFalse(m30_due(47))

    def test_stale_candles_record_nothing(self):
        # Market closed: last candle ended Friday, now is Monday.
        candles = flat_candles(ts("2026-12-18", 23))
        found, checked = check_timeframe(
            "15m", candles, DAILY, ts("2026-12-21", 1, 2), state={})
        self.assertEqual(found, [])
        self.assertIsNone(checked)

    def test_fresh_flat_market_no_setup_but_candle_checked(self):
        candles = flat_candles(ts("2026-12-21", 12))
        found, checked = check_timeframe(
            "15m", candles, DAILY, ts("2026-12-21", 12, 2), state={})
        self.assertEqual(found, [])
        self.assertEqual(checked, ts("2026-12-21", 12) - 900)

    def test_same_candle_not_checked_twice(self):
        candles = flat_candles(ts("2026-12-21", 12))
        state = {"15m": ts("2026-12-21", 12) - 900}
        found, checked = check_timeframe(
            "15m", candles, DAILY, ts("2026-12-21", 12, 2), state=state)
        self.assertEqual(found, [])
        self.assertIsNone(checked)

    def test_missing_ai_models_keep_raw_setups(self):
        # A fresh clone has no model files; raw versions must
        # still record setups instead of crashing on the AI copy.
        candles = flat_candles(ts("2026-12-21", 12))
        candles[-1] = {**candles[-1], "open": 100.0, "high": 103.0,
                       "low": 100.0, "close": 102.5}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(lower_bot, "ROOT", Path(tmp)):
                found, checked = check_timeframe(
                    "15m", candles, DAILY, ts("2026-12-21", 12, 2),
                    state={})
        names = [f["candidate"] for f in found]
        self.assertIn("m15_donchian", names)
        self.assertFalse(any("_ai_" in n or "_news_" in n
                             for n in names))

    def test_message_labels_experimental_and_negative_history(self):
        record = {"candidate": "m15_donchian", "timeframe": "15m",
                  "direction": "LONG", "entry_reference": 100.0,
                  "stop_loss": 90.0, "take_profit": 115.0}
        text = format_message(record)
        self.assertIn("M15 version, experimental", text)
        self.assertIn("won 41.7% of 5253 backtest trades", text)
        self.assertIn("-0.060R", text)

    def test_ai_record_and_message(self):
        raw = {"candidate": "m15_donchian", "timeframe": "15m",
               "direction": "LONG", "entry_reference": 100.0,
               "stop_loss": 90.0, "take_profit": 115.0,
               "decision_candle_time": 123,
               "evaluated_at": "2026-12-21T10:02:00+00:00"}
        record = ai_record(raw, 0.623)
        self.assertEqual(record["candidate"], "m15_ai_donchian")
        self.assertEqual(record["timeframe"], "15m_ai")
        self.assertEqual(record["model_probability"], 0.623)
        self.assertEqual(record["entry_reference"], 100.0)
        text = format_message(record)
        self.assertIn("M15-AI version, experimental", text)
        self.assertIn("62%", text)
        self.assertIn("does not know whether take profit will be hit", text)
        self.assertIn("older historical numbers do not apply", text)


if __name__ == "__main__":
    unittest.main()
