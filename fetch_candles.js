// Fetch recent candles from TradingView (no login needed).
// Usage: node fetch_candles.js <timeframe> <range> [symbol]
// Symbol defaults to OANDA:XAUUSD.
// Prints JSON array of {time, open, high, low, close, volume},
// newest first, time in epoch seconds UTC.
const TradingView = require('@mathieuc/tradingview');

const timeframe = process.argv[2] || '60';
const range = parseInt(process.argv[3] || '300', 10);

const client = new TradingView.Client();
const chart = new client.Session.Chart();
chart.setMarket(process.argv[4] || 'OANDA:XAUUSD',
  { timeframe, range });

let done = false;
chart.onUpdate(() => {
  const periods = chart.periods;
  if (!done && periods && periods.length >= range) {
    done = true;
    const candles = periods.map((p) => ({
      time: p.time,
      open: p.open,
      high: p.max,
      low: p.min,
      close: p.close,
      volume: p.volume,
    }));
    process.stdout.write(JSON.stringify(candles), () => {
      client.end();
      process.exit(0);
    });
  }
});
chart.onError((...err) => {
  console.error('chart error:', err.join(' '));
  process.exit(1);
});
setTimeout(() => {
  console.error('timeout fetching candles');
  process.exit(2);
}, 60000);
