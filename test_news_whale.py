import unittest
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from cot_whale import fade_allows, parse_reports, whale_state
from lower_bot import format_message
from news_filter import blocking_event, calendar_stale, news_record
from settle import settle_trade, summarize, version_of

JAKARTA = ZoneInfo("Asia/Jakarta")
SERVER = ZoneInfo("Europe/Bucharest")


def jakarta_ts(day, hour, minute=0):
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:{minute:02d}")
               .replace(tzinfo=JAKARTA).timestamp())


CALENDAR = {
    "coverage_until": "2026-12-31T23:59:00+00:00",
    "events": [
        {"name": "PCE/GDP/durable goods",
         "time_utc": "2026-12-23T13:30:00+00:00", "class": "release"},
        {"name": "FOMC decision",
         "time_utc": "2026-12-23T19:00:00+00:00", "class": "fomc"},
        {"name": "FOMC minutes",
         "time_utc": "2026-12-30T19:00:00+00:00", "class": "minutes"},
    ],
}

AI_RECORD = {"candidate": "m15_ai_donchian", "timeframe": "15m_ai",
             "direction": "LONG", "entry_reference": 100.0,
             "stop_loss": 90.0, "take_profit": 115.0,
             "model_probability": 0.62,
             "decision_candle_time": 0,
             "evaluated_at": "2026-12-23T10:02:00+00:00"}


class NewsFilterTest(unittest.TestCase):
    def test_entry_inside_release_window_blocked(self):
        # 23 Dec 20:30 Jakarta release: skip 20:15 to 21:30 Jakarta.
        self.assertIsNotNone(blocking_event(
            CALENDAR, jakarta_ts("2026-12-23", 20, 20)))
        self.assertIsNotNone(blocking_event(
            CALENDAR, jakarta_ts("2026-12-23", 21, 30)))
        self.assertIsNone(blocking_event(
            CALENDAR, jakarta_ts("2026-12-23", 20, 14)))
        self.assertIsNone(blocking_event(
            CALENDAR, jakarta_ts("2026-12-23", 21, 31)))

    def test_fomc_window_longer_and_minutes_excluded(self):
        # FOMC 23 Dec 19:00 UTC = 02:00 Jakarta next day, skip +90 min.
        fomc = int(datetime(2026, 12, 23, 19, 0,
                            tzinfo=timezone.utc).timestamp())
        self.assertIsNotNone(blocking_event(CALENDAR, fomc + 90 * 60))
        self.assertIsNone(blocking_event(CALENDAR, fomc + 91 * 60))
        minutes = int(datetime(2026, 12, 30, 19, 0,
                               tzinfo=timezone.utc).timestamp())
        self.assertIsNone(blocking_event(CALENDAR, minutes))

    def test_news_record_and_stale_flag(self):
        entry = jakarta_ts("2026-12-23", 18, 0)
        record = news_record(AI_RECORD, CALENDAR, entry)
        self.assertEqual(record["candidate"], "m15_news_donchian")
        self.assertEqual(record["timeframe"], "15m_news")
        self.assertNotIn("calendar_stale", record)
        self.assertIn("PCE", record["next_event_name"])
        blocked = news_record(AI_RECORD, CALENDAR,
                              jakarta_ts("2026-12-23", 20, 20))
        self.assertIsNone(blocked)
        self.assertTrue(calendar_stale(
            CALENDAR, jakarta_ts("2026-12-30", 12, 0)))
        self.assertFalse(calendar_stale(
            CALENDAR, jakarta_ts("2026-12-21", 12, 0)))

    def test_news_message_names_next_event_utc(self):
        record = news_record(AI_RECORD, CALENDAR,
                             jakarta_ts("2026-12-23", 18, 0))
        text = format_message(record)
        self.assertIn("M15-AI + News version", text)
        self.assertIn("passed the news filter", text)
        self.assertIn("13:30 UTC", text)


def server_ts(day, hour, minute=0):
    return int(datetime.fromisoformat(f"{day}T{hour:02d}:{minute:02d}")
               .replace(tzinfo=SERVER).timestamp())


class NewsSettleTest(unittest.TestCase):
    def test_open_position_closed_before_event(self):
        # Entry 15:00 server, PCE 13:30 UTC = 15:30 server (winter).
        # Position must exit at the 15:00 candle close (entry candle
        # starting 15:00 ends 15:15, the last close before 15:15),
        # even though a later candle would have hit take profit.
        trade = {"key": "m15_news_donchian:1",
                 "candidate": "m15_news_donchian", "direction": 1,
                 "entry": 100.0, "stop_loss": 90.0,
                 "take_profit": 115.0,
                 "entry_time": server_ts("2026-12-23", 15),
                 "server_day": "2026-12-23"}
        candles = [
            {"time": server_ts("2026-12-23", 15), "open": 100.0,
             "high": 104.0, "low": 99.0, "close": 103.0, "volume": 1},
            {"time": server_ts("2026-12-23", 15, 15), "open": 103.0,
             "high": 120.0, "low": 102.0, "close": 118.0, "volume": 1},
        ]
        after = server_ts("2026-12-23", 23) + 300
        out = settle_trade(trade, candles, after, events=CALENDAR)
        self.assertEqual(out["exit_reason"], "news_event_exit")
        self.assertEqual(out["exit"], 103.0)
        self.assertAlmostEqual(out["r"], 0.3 - 0.3 / 10)
        # The unfiltered twin keeps riding and hits take profit.
        twin = dict(trade, candidate="m15_ai_donchian")
        out_twin = settle_trade(twin, candles, after, events=CALENDAR)
        self.assertEqual(out_twin["exit_reason"], "take_profit")

    def test_versions_separate(self):
        self.assertEqual(version_of("m15_news_donchian"),
                         "M15-AI + News")
        self.assertEqual(version_of("whale_fade_donchian"),
                         "Whale Fade (H1)")
        self.assertEqual(version_of("m15_ai_donchian"), "M15-AI")
        text = summarize([], "2026-12-21")
        self.assertIn("M15-AI + News version", text)
        self.assertIn("Whale Fade (H1) version", text)


def cot_row(day, long_pos, short_pos):
    return {"report_date_as_yyyy_mm_dd": f"{day}T00:00:00.000",
            "m_money_positions_long_all": str(long_pos),
            "m_money_positions_short_all": str(short_pos)}


REPORTS = parse_reports([
    cot_row("2026-12-15", 130000, 24000),   # net 106000
    cot_row("2026-12-08", 125000, 25000),
    cot_row("2026-12-01", 121000, 28000),
    cot_row("2026-11-24", 123000, 21000),
    cot_row("2026-11-17", 122000, 19000),   # net 103000
    cot_row("2026-11-10", 127000, 15000),
])


class WhaleTest(unittest.TestCase):
    def test_release_lag(self):
        # Report Tue 15 Dec, released Fri 18 Dec: not usable on the
        # release day itself, usable from Sat 19 Dec.
        state = whale_state(REPORTS, date(2026, 12, 21))
        self.assertEqual(state["report_date"], "2026-12-15")
        self.assertEqual(state["whale_direction"], 1)
        self.assertEqual(state["net"], 106000)
        self.assertEqual(state["change_4w"], 3000)

    def test_unreleased_report_not_used(self):
        # On Fri 18 Dec the 15 Dec report is not yet usable under the
        # strict rule, so the 8 Dec report governs.
        state = whale_state(REPORTS, date(2026, 12, 18))
        self.assertEqual(state["report_date"], "2026-12-08")

    def test_stale_cot_no_trade(self):
        self.assertIsNone(whale_state(REPORTS, date(2026, 12, 28)))

    def test_fade_allows_only_opposite(self):
        self.assertTrue(fade_allows("SHORT", 1))
        self.assertFalse(fade_allows("LONG", 1))
        self.assertTrue(fade_allows("LONG", -1))
        self.assertFalse(fade_allows("SHORT", -1))
        self.assertFalse(fade_allows("LONG", 0))
        self.assertFalse(fade_allows("SHORT", 0))


if __name__ == "__main__":
    unittest.main()
