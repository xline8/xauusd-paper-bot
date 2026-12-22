import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from loss_review import format_reviews, review_loss, week_window

SERVER = ZoneInfo("Europe/Bucharest")
DAY = "2026-12-22"


def ts(hour, minute=0):
    return int(datetime.fromisoformat(f"{DAY}T{hour:02d}:{minute:02d}")
               .replace(tzinfo=SERVER).timestamp())


def candle(hour, high, low, close, minute=0, open_price=None):
    return {"time": ts(hour, minute), "open": open_price or close,
            "high": high, "low": low, "close": close, "volume": 1}


def outcome(reason="stop_loss", direction="SHORT", entry=100.0,
            exit_price=105.25, pnl=-5.55):
    return {"key": "m15_donchian:1", "candidate": "m15_donchian",
            "version": "M15", "server_day": DAY,
            "direction": direction, "entry": entry,
            "stop_loss": 105.25 if direction == "SHORT" else 94.75,
            "exit": exit_price, "exit_reason": reason,
            "entry_time": ts(15), "lot": 0.01, "pnl_usd": pnl,
            "balance_after": 4.45, "r": -1.06}


def trade(direction=-1, entry=100.0, tp=92.125):
    return {"key": "m15_donchian:1", "candidate": "m15_donchian",
            "direction": direction, "entry": entry,
            "stop_loss": 105.25 if direction == -1 else 94.75,
            "take_profit": tp, "entry_time": ts(15),
            "server_day": DAY}


class ReviewLossTest(unittest.TestCase):
    def test_wrong_direction_against_the_day(self):
        # Short at 100, price barely dips then rises through the
        # stop; the day as a whole rose, so the short fought it.
        candles = [candle(1, 96, 95, 95.5, open_price=95),
                   candle(15, 102, 99.8, 101.5),
                   candle(15, 106, 101, 105.5, minute=15),
                   candle(22, 108, 104, 107.5)]
        review = review_loss(outcome(), trade(), candles)
        self.assertEqual(review["category"],
                         "wrong_direction_against_day")
        self.assertFalse(review["tp_after_exit"])
        self.assertGreater(review["day_move_pips"], 50)

    def test_false_stop_when_target_reached_after(self):
        # Stop touched first, then price falls to the target the
        # same day: the stop or the entry timing was the problem,
        # not the direction.
        candles = [candle(1, 101, 99, 100, open_price=100),
                   candle(15, 106, 99, 104),
                   candle(17, 100, 91, 93),
                   candle(22, 96, 92, 94)]
        review = review_loss(outcome(), trade(), candles)
        self.assertEqual(review["category"], "false_stop")
        self.assertTrue(review["tp_after_exit"])

    def test_near_target_then_reversal(self):
        # Long at 100, target 107.875: price reaches 107 then
        # reverses through the stop without reaching target later.
        candles = [candle(1, 101, 99, 100, open_price=100),
                   candle(15, 107, 100.5, 106),
                   candle(16, 106, 94, 95),
                   candle(22, 99, 95, 98)]
        review = review_loss(
            outcome(direction="LONG", exit_price=94.75),
            trade(direction=1, tp=107.875), candles)
        self.assertEqual(review["category"], "near_tp_reversal")

    def test_stop_out_is_a_sizing_loss(self):
        candles = [candle(1, 101, 99, 100, open_price=100),
                   candle(15, 104.5, 99, 104),
                   candle(22, 106, 100, 105)]
        review = review_loss(
            outcome(reason="stop_out", exit_price=104.45, pnl=-4.45),
            trade(), candles)
        self.assertEqual(review["category"], "stop_out")


class FormatReviewsTest(unittest.TestCase):
    def test_identical_losses_grouped_and_counted_once(self):
        candles = [candle(1, 96, 95, 95.5, open_price=95),
                   candle(15, 102, 99.8, 101.5),
                   candle(15, 106, 101, 105.5, minute=15),
                   candle(22, 108, 104, 107.5)]
        reviews = []
        for candidate, version in [("m15_donchian", "M15"),
                                   ("meta_donchian", "H1")]:
            row = outcome()
            row["candidate"], row["version"] = candidate, version
            row["key"] = f"{candidate}:1"
            reviews.append(review_loss(row, trade(), candles))
        text = format_reviews(reviews, reviews)
        self.assertIn("m15_donchian", text)
        self.assertIn("meta_donchian", text)
        self.assertIn("1 event", text)
        self.assertIn("not changed this week", text)
        self.assertIn("Weekly review", text)

    def test_no_losses(self):
        text = format_reviews([], [])
        self.assertIn("No losing trades this week", text)


class WeekWindowTest(unittest.TestCase):
    def test_friday_close_covers_monday_to_friday(self):
        from datetime import date
        self.assertEqual(week_window(date(2026, 12, 25)),
                         ("2026-12-21", "2026-12-25"))

    def test_midweek_points_at_last_completed_week(self):
        from datetime import date
        # Wednesday 23 Dec: the last completed market week ended
        # Friday 18 Dec, so a catch-up run reviews that week,
        # never the half-finished current one.
        self.assertEqual(week_window(date(2026, 12, 23)),
                         ("2026-12-14", "2026-12-18"))


if __name__ == "__main__":
    unittest.main()
