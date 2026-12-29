<a id="top"></a>

<div align="center">

# 🥇 xauusd-paper-bot

*Seven gold trading strategies paper-trading side by side under realistic broker rules, so forward evidence decides which ones work.*

[![Python](https://img.shields.io/badge/Python-3.12-blue?style=flat-square)](https://www.python.org/)
[![Node](https://img.shields.io/badge/Node-candle%20fetch-green?style=flat-square)](https://nodejs.org/)
[![Data](https://img.shields.io/badge/Data-OANDA%20XAU%2FUSD%20via%20TradingView-orange?style=flat-square)](https://www.tradingview.com/)
[![Paper only](https://img.shields.io/badge/Mode-paper%20only-red?style=flat-square)](#overview)
[![Tests](https://img.shields.io/badge/Tests-101%20passing-brightgreen?style=flat-square)](#testing)

[Overview](#overview) · [Features](#features) · [How It Works](#how-it-works) · [Getting Started](#getting-started) · [CLI Usage](#cli-usage) · [Project Structure](#project-structure) · [Testing](#testing) · [Limitations](#limitations) · [Credits](#credits)

</div>

---

> xauusd-paper-bot records intraday XAU/USD setups from seven strategy versions, settles each one at market close, and reports wins, losses, pips, and balance per version. Every version trades a simulated 10 USD portfolio toward 10,000 USD under realistic Exness Standard rules. It sends no orders and risks no money.

## Overview

Backtests flatter strategies: parameters get tuned on the same history that judges them, and the winners are usually luck. This project takes the opposite approach. Seven strategy versions run at the same time on live candles, each with its own simulated portfolio, and every setup is recorded before its outcome is known. The market close report settles trades in entry order and shows the balance each version actually earned or lost.

The versions are deliberate comparisons, not seven bets on the same idea: raw textbook signals against AI-filtered ones, an AI version with a news-event filter against its unfiltered twin, and a version that only trades against large speculators in gold futures. Judging rules were frozen before the first setup, including minimum sample sizes, so a lucky week cannot be declared a verdict.

This is not a signal service and not financial advice. No version is proven to win; collecting honest forward evidence is the entire point.


> [!IMPORTANT]
> Paper trading only. The bot never logs in to a broker, never places an order, and its setups are evidence records, not recommendations. At a 10 USD balance the 0.01 minimum lot makes one stop loss cost 5.25 USD, over half the balance, so versions can and do die quickly. That is the realistic outcome being measured, not a bug.

## Features

| Capability | Detail |
|---|---|
| Seven versions, one clock | H1, M30, M15, M30-AI, M15-AI, M15-AI + News (news filter), Whale Fade (H1, against the COT whale) |
| Realistic broker rules | 0.01 minimum lot, 0.01 steps, 20% target risk rounded down, stop-out at 0% equity, 0.30 price units of costs per round trip |
| Fixed stop loss | 52.5 pips (5.25 price units) for every version; take profit 1:1.5, bollinger 1:1 |
| Frozen judging rules | News version: no verdict before 30 event windows or 200 setups. Whale version: no verdict before 100 forward trades |
| Stale-candle guard | On market holidays the bot reports the market closed instead of reusing an old decision candle |
| Early hit notices | One notice per setup when take profit, stop loss, or stop-out is touched; the close report stays official |
| Loss review | At the end of each market week every losing trade of that week gets a plain-language cause from its candle path, and recurring causes accumulate across weeks |
| Daily data collection | After each market close, closed M15/M30/H1/daily candles are appended to a live dataset, deduplicated by timestamp |
| Round revival | A dead version restarts automatically as a new round with fresh paper equity; earlier rounds stay recorded and counted |
| Trend versions (`trend_bot.py`) | Three separate M15 families (donchian, bollinger, macd) with a 30 pip stop, an H1 EMA200 big-trend filter, the news filter, and merged dollar/yield direction (TVC:DXY and TVC:US10Y against their H1 EMA200), cheatsheet-pattern, and support/resistance-zone filters (rules version 2, not backtested as a set), each with its own 10 USD portfolio and record files. Validation 2022-2023 lost money for all three (-0.380, -0.487, -0.253 USD per trade); unproven evidence collectors |

## How It Works

| Layer | What it does |
|---|---|
| Candle fetch (`fetch_candles.js`) | OANDA:XAUUSD candles from TradingView, no login. This is the current data source |
| Daily check (`bot.py`) | Two daily short rules plus an always-trading daily control, decided on the 14:00 broker-server candle |
| Hourly check (`hourly_bot.py`) | H1 meta-labeled candidates (donchian, bollinger, macd, pooled) in liquid hours 08:00–18:00 server time, plus the whale version |
| Lower timeframes (`lower_bot.py`) | M15/M30 raw primaries, the same primaries filtered by per-timeframe meta-models, and the news-filter clone |
| Trend versions (`trend_bot.py`) | Separate M15 donchian, bollinger, and macd with a 30 pip stop, H1 EMA200 trend filter, news filter, dollar/yield, pattern, and zone filters, one open setup per family, own settlement and close report |
| News filter (`news_filter.py`) | Skips entries around CPI/NFP/PCE-class releases and FOMC decisions; closes open positions before an event window, in that version only |
| Whale filter (`cot_whale.py`) | CFTC disaggregated COT managed-money positioning; trades only against a crowded, rising whale, never on stale reports |
| Sizing (`sizing.py`) | Broker lot, stop-out level, fixed levels, and version balances from settled outcomes plus round deposits |
| Settlement (`settle.py`) | Judges each setup against 15-minute candles: take profit, stop loss, stop-out, news exit, or market close, whichever comes first. A candle touching both sides counts as adverse |
| Loss review (`loss_review.py`) | At the end of each market week, classifies each loss of that week after settlement: wrong direction, fighting the day's move, stop hit before the target was later reached, near-target reversal, or stop-out from the minimum lot. Identical entries across versions count as one market event. Strategies never change on one week's losses; a cause repeated in at least 10 unique losing events, at least 40% of at least 20, earns a separate improved paper version while the old one keeps running |
| Collection (`collect_data.py`) | Appends closed candles to a separate live dataset after market close, with an independent daily cross-check source |

Frozen constants: start equity 10 USD, target 10,000 USD, risk fraction 0.20, minimum lot 0.01, lot step 0.01, fixed stop distance 5.25, cost 0.30 price units per round trip, meta-model thresholds 0.50 (donchian, macd) and 0.55 (bollinger).

Each setup is its own message, separated in bot output by a `=== PESAN BARU ===` marker line that the delivery worker splits on, with strategy name and win rate in the header, a compact backtest row, risk percent, and stop-out warnings. Hit notices are likewise one per message. The close report uses the same compact table shape per version, with capital including revival rounds.

Historical backtest numbers shown in setup messages come from 2014–2023 research with the same fixed stop and costs, for raw families only. AI, news, whale, and daily candidates have no fixed-stop backtest yet, and their messages say so instead of quoting numbers that do not apply.

Known dead ends stay out: scalping below M15, classic indicator families without a filter, and SMC/ICT patterns defined objectively all tested negative after costs in the research phase. They are not in this bot.

## Getting Started

Prerequisites:

- Python 3.12
- Node.js, for the candle fetcher
- A scheduler (cron or equivalent) if the checks should run unattended

Install:

```bash
git clone https://github.com/xline8/xauusd-paper-bot.git
cd xauusd-paper-bot
npm install
pip install -r requirements.txt
python3 patch_proxy.py
```

A fresh clone starts from zero: recorded setups, outcomes, model files, and state files are kept out of git, so balances start at 10 USD per version and the AI versions are skipped until their meta-models are trained, while the raw, daily, and whale versions run as they are. The committed `events.json` calendar and `cot_cache.json` snapshot carry their own dates; refresh them before relying on the news or whale versions.

First run, a single daily check. It reads the 14:00 broker-server
decision candle, so run it after that candle closes at 15:00 server
time; earlier in the day it reports the market as closed instead of
trading on yesterday's candle:

```bash
python3 bot.py
```

## CLI Usage

Daily setup check, prints the day's setup or reports none:

```bash
python3 bot.py
```

Hourly H1 check, silent unless a candidate fires:

```bash
python3 hourly_bot.py
```

<details>
<summary>All entry points</summary>

```bash
python3 lower_bot.py     # M15/M30 raw, AI, and news-filter checks
python3 hit_check.py     # early TP/SL/stop-out touch notices
python3 settle.py        # market-close settlement and portfolio report
python3 loss_review.py   # weekly review of why losing trades lost
python3 collect_data.py  # append closed candles to the live dataset
python3 trend_bot.py check   # M15 trend-filtered setup and hit check
python3 trend_bot.py settle  # trend versions close report
```

Scheduling is external. Times below are broker-server time (Europe/Bucharest, daylight saving included). The reference setup runs the daily check on weekday evenings after 15:00, the hourly check a few minutes after each hour closes during market hours, the lower-timeframe check every 15 minutes aligned to candle closes, settlement and data collection after the 23:00 close, and the loss review with the Saturday settlement at the end of the market week.

</details>

## Project Structure

```text
xauusd-paper-bot/
├── bot.py                  # daily check, shared candle fetching
├── hourly_bot.py           # H1 candidates and the whale version
├── lower_bot.py            # M15/M30 raw, AI, news-filter versions
├── trend_bot.py            # separate M15 trend-filtered versions
├── patterns.py             # frozen cheatsheet pattern detection
├── hit_check.py            # early TP/SL/stop-out notices, once each
├── settle.py               # market-close settlement and report
├── loss_review.py          # weekly per-loss cause review
├── strategies.py           # strategy families and meta-model features
├── sizing.py               # broker lot, stop-out, balances, deposits
├── messages.py             # renders every user-facing message
├── strings_en.py           # English message catalog (data only)
├── strings_id.py           # Indonesian message catalog (data only)
├── collect_data.py         # live dataset collection after close
├── news_filter.py          # event windows for the news version
├── events.json             # curated economic calendar
├── cot_whale.py            # COT fetch and whale state
├── cot_cache.json          # cached COT reports
├── deposits.jsonl          # round revival deposits
├── fetch_candles.js        # TradingView candle fetcher (Node)
├── fetch_history.js        # historical candle fetch helper
├── patch_proxy.py          # proxy patch for the Node fetcher
├── train_lower_models.py   # trains M15/M30 meta-models
├── test_*.py               # test suite, 101 tests
├── package.json            # Node dependencies
├── requirements.txt        # Python dependencies
└── README.md
```

Recorded setups (`setups.jsonl`), outcomes (`outcomes.jsonl`), model files (`*.pkl`), and runtime state are generated locally and kept out of git.

## Testing

```bash
python -m pytest -q
```

101 tests passing. The suite covers broker sizing and stop-out levels, settlement order and adverse-candle rules, loss-cause classification, stale-candle guards, hit notices firing once per setup, news and whale filter windows, the lower-timeframe checks, and the trend versions (trend filter, 30 pip stop, one open setup, auto-revival, settlement, and the merged dollar/yield, pattern, and zone filters). The suite also includes golden tests that pin the exact message wording in both languages.

## Limitations

The candle source is an unofficial TradingView feed. If that path closes or changes, the bot stops receiving data until the fetcher is repaired or replaced; this is the project's largest longevity risk. Prices are OANDA quotes, not Exness quotes, so spreads and fills differ slightly from a real Exness account.

Simultaneous setups in one version each size against the balance before that trade in settlement order. A real account would share one equity pool across open positions, so combined floating loss is understated when several setups overlap.

Loss causes are read from 15-minute candle extremes, so the order of moves inside one candle is unknown and each loss gets one main cause even when several contributed. The review records evidence for a later version change; it never retunes a running version by itself.

Meta-models were trained on history through 2023 and are not retrained automatically. If market character shifts, filter quality decays; the forward record is how that decay gets measured. The economic calendar is curated by hand from official schedules and goes stale if not refreshed; records are flagged when coverage runs low.

Nothing here has been tested on Windows or macOS. The reference environment is Linux with an HTTP proxy, which `patch_proxy.py` exists to handle.

## Contributing

Keep changes small and one logical change per commit, with tests and documentation updated in the same commit. Any change to a frozen constant, threshold, or judging rule needs the reason recorded in the commit body, because silently moving a rule invalidates the forward evidence collected under it. The test suite must pass before anything is called done.

## Credits

Candle data comes through the unofficial TradingView client
[@mathieuc/tradingview](https://www.npmjs.com/package/@mathieuc/tradingview)
([Mathieu2301/TradingView-API](https://github.com/Mathieu2301/TradingView-API)),
which this project found via
[neosun100/tradingview-api-python](https://github.com/neosun100/tradingview-api-python).
Historical research data comes from
[xline8/xau-usd-historical-data](https://github.com/xline8/xau-usd-historical-data),
XAU/USD candles from 2004 to 2026 across nine timeframes. Daily
cross-check data comes from the free
[xaus.com API](https://xaus.com/api/). Positioning data comes from
the CFTC's public Commitments of Traders reports.

## License

MIT. See [LICENSE](LICENSE).


<div align="center">

Paper trading research only. Not financial advice, not a signal service, and not affiliated with TradingView, OANDA, or Exness.

[Back to Top](#top)

</div>
