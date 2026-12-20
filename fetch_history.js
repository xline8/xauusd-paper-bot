// Fetch XAUUSD 1h history for a bounded period (epoch seconds).
// Usage: node fetch_history.js <from> <to>
// Prints JSON candles ascending. Period must end before 2024 to
// protect the sealed hold-out.
const TradingView = require('@mathieuc/tradingview');

const from = parseInt(process.argv[2], 10);
const to = parseInt(process.argv[3], 10);
if (to > 1704067200) { // 2024-01-01 UTC, exclusive bound
  console.error('refusing: period touches sealed hold-out era');
  process.exit(3);
}

const client = new TradingView.Client();
const chart = new client.Session.Chart();
chart.setMarket('OANDA:XAUUSD', { timeframe: '60', range: 5000, from, to });

let done = false;
chart.onUpdate(() => {
  const periods = chart.periods;
  if (!done && periods && periods.length > 100) {
    // Give the socket a moment to deliver the full range.
    setTimeout(() => {
      if (done) return;
      done = true;
      const candles = chart.periods
        .filter((p) => p.time >= from && p.time < to)
        .map((p) => ({
          time: p.time, open: p.open, high: p.max, low: p.min,
          close: p.close, volume: p.volume,
        }))
        .sort((a, b) => a.time - b.time);
      console.log(JSON.stringify(candles));
      client.end();
      process.exit(0);
    }, 3000);
  }
});
chart.onError((...err) => {
  console.error('chart error:', err.join(' '));
  process.exit(1);
});
setTimeout(() => {
  console.error('timeout');
  process.exit(2);
}, 90000);
