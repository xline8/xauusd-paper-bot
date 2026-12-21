import json
from datetime import datetime
from zoneinfo import ZoneInfo

from hit_check import check, detect_hit, format_hit, load_state

SERVER_TZ = ZoneInfo("Europe/Bucharest")
NOW = datetime(2026, 12, 21, 16, 0, tzinfo=SERVER_TZ)


def trade(direction=1, candidate="m15_macd"):
    entry = 3600.0
    return {
        "key": f"{candidate}:1",
        "candidate": candidate,
        "direction": direction,
        "entry": entry,
        "stop_loss": entry - 50 * direction,
        "take_profit": entry + 75 * direction,
        "entry_time": int(NOW.timestamp()) - 3600,
        "server_day": "2026-12-21",
    }


def candle(high, low, offset=0):
    return {"time": int(NOW.timestamp()) - 3600 + offset,
            "open": 3600.0, "high": high, "low": low,
            "close": 3600.0, "volume": 1}


def test_long_take_profit():
    assert detect_hit(trade(1), [candle(3680.0, 3595.0)]) == ("TP", False)


def test_long_stop_out_before_stop_loss():
    # Wide $50 stop at $10 balance: stop-out $9.70 adverse first.
    assert detect_hit(trade(1), [candle(3610.0, 3540.0)]) == ("SO", False)


def test_short_take_profit():
    assert detect_hit(trade(-1), [candle(3605.0, 3520.0)]) == ("TP", False)


def test_short_stop_out_before_stop_loss():
    assert detect_hit(trade(-1), [candle(3660.0, 3590.0)]) == ("SO", False)


def test_both_touch_counts_as_stop_loss():
    assert detect_hit(trade(1), [candle(3680.0, 3540.0)]) == ("SO", True)


def test_no_touch_is_silent():
    assert detect_hit(trade(1), [candle(3650.0, 3595.0)]) is None


def write_setup(path, evaluated_at="2026-12-21T06:32:27+00:00"):
    record = {
        "candidate": "m15_macd", "timeframe": "15m",
        "direction": "SHORT", "entry_reference": 3659.06,
        "stop_loss": 3709.15, "take_profit": 3583.93,
        "decision_candle_time": 1797833700,
        "evaluated_at": evaluated_at,
    }
    path.write_text(json.dumps(record) + "\n")


def test_notify_once_only(tmp_path):
    setups = tmp_path / "setups.jsonl"
    state = tmp_path / "hits_notified.json"
    write_setup(setups)
    candles = [{"time": 1797834600, "open": 3659.0, "high": 3660.0,
                "low": 3580.0, "close": 3585.0, "volume": 1}]
    first = check(setups, state, candles, NOW)
    assert first is not None and "kena take profit" in first
    assert check(setups, state, candles, NOW) is None


def test_backdated_record_never_notifies(tmp_path):
    setups = tmp_path / "setups.jsonl"
    state = tmp_path / "hits_notified.json"
    write_setup(setups, evaluated_at="2026-12-18T06:32:27+00:00")
    candles = [{"time": 1797834600, "open": 3659.0, "high": 3660.0,
                "low": 3580.0, "close": 3585.0, "volume": 1}]
    assert check(setups, state, candles, NOW) is None
    assert not state.exists()


def test_corrupt_state_falls_back_to_empty(tmp_path):
    state = tmp_path / "hits_notified.json"
    state.write_text("{bukan json")
    assert load_state(state) == set()


def test_message_numbers_use_decimal_commas():
    text = format_hit(trade(-1), "TP", False, balance=10.0)
    assert "versi M15" in text
    assert "+750 pips" in text
    assert "1,49R" in text
    assert "+$74,70" in text
