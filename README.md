# XAU/USD paper bot

Paper trading only. Seven versions run side by side, each with its
own simulated portfolio starting at 10 USD, target 10,000 USD.
None of them is proven to win; this is forward evidence
collection, not financial advice.

Since 2026-12-21 all seven versions use realistic Exness Standard
broker rules, at the owner's choice:

- Lot: target risk stays 20% of the version balance, but the
  actual lot is the equivalent lot rounded down to 0.01 steps
  with a 0.01 minimum (one gold lot is 100 ounces). At a 10 USD
  balance every setup therefore takes 0.01 lot and the real risk
  is far above 20%.
- Stop loss: fixed 52.5 pips (1 pip = 0.10 price units, so 5.25)
  for every version. Take profit keeps each family's
  risk:reward: donchian, macd, daily, whale, and news-on-M15-AI
  families 1:1.5 (7.875, 78.75 pips), bollinger 1:1 (5.25).
  At 10 USD and 0.01 lot the stop loss risks 5.25 USD, 52.5% of
  the balance, and is reached before stop-out.
- Stop-out: a position is force-closed when the floating loss
  plus costs reaches the version balance (Exness stop-out 0%).
  Whichever of take profit, stop loss, stop-out, news pre-event
  exit, or market close comes first decides; a candle touching
  both an adverse and a favorable level counts as adverse.
- Costs: spread 0.20 (observed by the owner) plus slippage 0.05
  per side, 0.30 price units per round trip.
- Dead versions: at balance zero a version stops recording new
  setups and its messages stop. It is never reset silently; the
  close report shows balance $0 and status habis.
- Multiple simultaneous setups in one version each use the
  balance before that trade in settlement order. That is a
  simplification: a real account would share one equity pool
  across open positions.
- The m15_macd setup recorded earlier on 2026-12-21 keeps its
  recorded ATR-based levels for settlement and hit notification;
  history is not rewritten. The fixed stop applies to setups
  recorded after the conversion. No version had settled trades
  at conversion time, so every portfolio cleanly starts realistic
  from 10 USD. Honest expectation: 10 USD versions will likely
  die quickly, because one stop loss costs over half the balance
  and the minimum lot cannot shrink.
- Historical numbers in setup messages are the fixed-stop
  backtest (2014-2023, costs 0.30) for raw families only. AI,
  news, whale, and daily candidates have no fixed-stop backtest
  yet and their messages say the old ATR-stop numbers do not
  apply.

Stale candles never become setups: on a market holiday the daily
check reports the market as closed instead of reusing an earlier
day's decision candle, and the hourly check stays silent when its
newest closed candle is over an hour old, matching the M15/M30
guard. When a setup's take profit, stop loss, or stop-out level
is touched during the day, the 15-minute check sends one early
notice per setup; the market close report stays the official
result, with lot used, dollar profit, and balance per version.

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
  are stale: no trade, never a guessed direction. The old
  ATR-stop backtest (+0.047R, 492 trades) does not apply under
  the fixed stop and is not shown in messages. Judging: forward
  expectancy, no verdict before 100 forward trades.

## Files

- bot.py: daily check and shared candle fetching.
- hourly_bot.py: H1 hourly candidates and the whale version.
- lower_bot.py: M15/M30 raw, AI, and news-filter versions.
- news_filter.py and events.json: event windows and calendar.
- cot_whale.py and cot_cache.json: COT fetch, cache, whale state.
- hit_check.py: early TP/SL/stop-out touch notices for today's setups,
  once each, tracked in hits_notified.json.
- sizing.py: realistic lot, stop-out level, fixed levels,
  version balances.
- settle.py: market-close settlement and the seven-portfolio
  report.
- setups.jsonl and outcomes.jsonl: recorded setups and results,
  kept out of git.
