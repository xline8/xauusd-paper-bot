import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from bot import evaluate, format_message
from hourly_bot import candle_is_fresh

SERVER = ZoneInfo("Europe/Bucharest")


def server_ts(day, hour):
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:00")
               .replace(tzinfo=SERVER).timestamp())


def daily_bars(count=20):
    return [{"time": 0, "open": 100.0, "high": 101.0, "low": 99.0,
             "close": 100.0, "volume": 1} for _ in range(count)]


class DailyStaleTest(unittest.TestCase):
    def test_holiday_reuses_no_yesterday_candle(self):
        # Christmas Day: market closed, newest 14:00 candle is Dec 24.
        hourly = [{"time": server_ts("2026-12-24", 14), "open": 100.0,
                   "high": 101.0, "low": 99.0, "close": 100.0,
                   "volume": 1}]
        now = datetime(2026, 12, 25, 13, 5, tzinfo=timezone.utc)
        record = evaluate(hourly, daily_bars(), now=now)
        self.assertEqual(record["status"], "stale_decision_candle")
        self.assertNotIn("daily_always", record)
        self.assertIn("there is no setup today", format_message(record))

    def test_same_day_candle_still_evaluates(self):
        hourly = [{"time": server_ts("2026-12-21", 14), "open": 100.0,
                   "high": 101.0, "low": 99.0, "close": 100.0,
                   "volume": 1}]
        now = datetime(2026, 12, 21, 13, 5, tzinfo=timezone.utc)
        record = evaluate(hourly, daily_bars(), now=now)
        self.assertEqual(record["decision_day_server"], "2026-12-21")
        self.assertIn("daily_always", record)


class HourlyFreshTest(unittest.TestCase):
    def test_candle_closed_over_an_hour_ago_is_stale(self):
        start = server_ts("2026-12-24", 14)
        self.assertTrue(candle_is_fresh(start, start + 3600 + 300))
        self.assertFalse(candle_is_fresh(start, start + 3600 + 3601))


if __name__ == "__main__":
    unittest.main()
