# XAU/USD paper bot

Paper trading only. Seven versions run side by side, each with its
own simulated portfolio starting at 10 USD, risking 20% of the
balance per setup, target 10,000 USD. None of them is proven to
win; this is forward evidence collection, not financial advice.
Stale candles never become setups: on a market holiday the daily
check reports the market as closed instead of reusing an earlier
day's decision candle, and the hourly check stays silent when its
newest closed candle is over an hour old, matching the M15/M30
guard. Results are settled at market close in R after a 0.40 price-unit
cost assumption, stop loss counted first when one candle touches
both stop and target. Setup messages and the close report also show
the equivalent lot for the 20% risk (one gold lot is 100 ounces),
which at a 10 USD balance sits below the usual 0.01 broker minimum;
that is display only, the simulation allows any fraction. When a
setup's take profit or stop loss is touched during the day, the
15-minute check also sends one early notice per setup; the market
close report stays the official result.

## Versions

- H1: daily rules plus hourly meta-labeled candidates
  (donchian, bollinger, macd, pooled), decision hours 08:00-18:00
  broker-server time.
- M30 and M15: raw donchian, bollinger, macd primaries, textbook
  parameters. The control group.
- M30-AI and M15-AI: the same primaries filtered by a meta-model
  trained on that timeframe's own history, fixed thresholds
  (donchian and macd 0.50, bollinger 0.55). The raw setup is always
  recorded too, so raw against AI stays a clean comparison.
- M15-AI + Berita: clone of M15-AI with a news-event filter,
  pre-registered 2026-12-21. Entries are skipped from 15 minutes
  before to 60 minutes after CPI/NFP/PCE-class releases and 15
  minutes before to 90 minutes after FOMC decisions. An open
  position is closed at the last candle close before an event
  window starts, in this version only. The calendar lives in
  events.json, curated from official schedules and refreshed
  weekly; FOMC minutes are not a decision and never block. If
  calendar coverage ends within three days, records are flagged
  calendar_stale. Judging: expectancy, drawdown, and stops hit in
  event windows against the unfiltered M15-AI twin on identical
  setups. No verdict before 30 event windows or 200 setups.
- Lawan Paus (H1): raw H1 donchian setups taken only against the
  COT whale, pre-registered 2026-12-21. The whale is managed money
  in gold futures (CFTC disaggregated COT). Net long and rising
  versus four reports ago means only shorts; net short and falling
  means only longs; otherwise no trade. A report is usable only
  when its release date (report date plus three days) is strictly
  before the setup's server date, and reports older than ten days
  are stale: no trade, never a guessed direction. Historical
  backtest 2014-2023: +0.047R per trade, 492 trades, win rate
  46.7%, unstable between periods, unproven. Judging: forward
  expectancy against that +0.047R, no verdict before 100 forward
  trades.

## Files

- bot.py: daily check and shared candle fetching.
- hourly_bot.py: H1 hourly candidates and the whale version.
- lower_bot.py: M15/M30 raw, AI, and news-filter versions.
- news_filter.py and events.json: event windows and calendar.
- cot_whale.py and cot_cache.json: COT fetch, cache, whale state.
- hit_check.py: early TP/SL touch notices for today's setups,
  once each, tracked in hits_notified.json.
- settle.py: market-close settlement and the seven-portfolio
  report.
- setups.jsonl and outcomes.jsonl: recorded setups and results,
  kept out of git.
