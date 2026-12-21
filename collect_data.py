"""Collect live candles after each market close into the live dataset.

Merges TradingView OANDA:XAUUSD candles into data/live/ in the
research repo, deduplicated by timestamp, so the dataset keeps
growing and future holes never form. Kept separate from the raw
historical dataset and the sealed hold-out: different source
(OANDA via TradingView, UTC timestamps), never mixed silently.
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bot import fetch  # noqa: E402

LIVE_DIR = Path.home() / "workspace" / "xauusd-research" / "data" / "live"
TIMEFRAMES = {"15": "XAU_15m_live.csv", "30": "XAU_30m_live.csv",
              "60": "XAU_1h_live.csv", "D": "XAU_1d_live.csv"}
FIELDS = ["time_utc", "open", "high", "low", "close", "volume",
          "source"]


def load_existing(path: Path) -> dict[int, dict]:
    rows = {}
    if path.exists():
        with open(path, newline="") as handle:
            for row in csv.DictReader(handle):
                rows[int(row["time_utc"])] = row
    return rows


def collect(timeframe: str, filename: str) -> dict:
    path = LIVE_DIR / filename
    rows = load_existing(path)
    before = len(rows)
    candles = fetch(timeframe, 5000)
    now = datetime.now(timezone.utc).timestamp()
    step = {"15": 900, "30": 1800, "60": 3600, "D": 86400}[timeframe]
    added = 0
    for candle in candles:
        if candle["time"] + step > now:
            continue  # still-forming candle, wait for the close
        if candle["time"] not in rows:
            added += 1
        rows[candle["time"]] = {
            "time_utc": candle["time"], "open": candle["open"],
            "high": candle["high"], "low": candle["low"],
            "close": candle["close"], "volume": candle["volume"],
            "source": "OANDA:XAUUSD via TradingView",
        }
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for time_utc in sorted(rows):
            writer.writerow(rows[time_utc])
    times = sorted(rows)
    return {"timeframe": timeframe, "before": before, "added": added,
            "total": len(rows),
            "from": datetime.fromtimestamp(times[0], timezone.utc),
            "to": datetime.fromtimestamp(times[-1], timezone.utc)}


def main() -> int:
    for timeframe, filename in TIMEFRAMES.items():
        result = collect(timeframe, filename)
        print(f"{result['timeframe']}: +{result['added']} candle baru, "
              f"total {result['total']}, "
              f"{result['from']:%Y-%m-%d} s.d. {result['to']:%Y-%m-%d %H:%M} UTC")
    return 0


if __name__ == "__main__":
    sys.exit(main())
