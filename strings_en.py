"""English message text. Data only, no logic."""

DECIMAL = "."
THOUSANDS = ","
EVENT_TZ = "UTC"
EVENT_TZ_LABEL = "UTC"

VERSION_LABELS = {
    "H1": "H1",
    "M30": "M30",
    "M15": "M15",
    "M30-AI": "M30-AI",
    "M15-AI": "M15-AI",
    "M15-AI + Berita": "M15-AI + News",
    "M15-AI + News": "M15-AI + News",
    "Lawan Paus (H1)": "Whale Fade (H1)",
    "Whale Fade (H1)": "Whale Fade (H1)",
}

CATEGORY_LABELS = {
    "stop_out": "balance wiped out before the stop loss (position size)",
    "false_stop": "stop loss hit first, target reached afterwards",
    "near_tp_reversal": "nearly reached the target, then reversed",
    "gave_back": "was in profit, then reversed",
    "wrong_direction_against_day":
        "wrong direction, against the day's move",
    "wrong_direction": "wrong direction from the start",
    "no_follow_through": "never reached the target by market close",
    "news_exit": "closed before a major announcement",
    "reversal": "price reversed after entry",
}

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
             "Saturday", "Sunday"]

HIT_NAMES = {
    "TP": "take profit",
    "SL": "stop loss",
    "SO": "stop-out (balance wiped out, position force-closed)",
}

TEXT = {
    "fixed_sl_note": (
        "Fixed 52.5 pip stop loss; this candidate has no backtest "
        "at this distance yet, so older historical numbers do not "
        "apply"),
    "bot_stale": (
        "XAU/USD: the market appears closed today (last decision "
        "candle from {day}), so there is no setup today. (Paper "
        "mode; the strategy is not proven.)"),
    "daily_setup": (
        "\n\nDAILY XAU/USD SETUP {direction} (paper, control "
        "candidate)\n"
        "Rule: always trade against yesterday's direction\n"
        "{fixed_sl_note}\n"
        "Entry around: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}"),
    "bot_no_setup": (
        "XAU/USD {day}: no setup from the selective rules today. "
        "(Paper mode; the strategy is not proven.)"),
    "bot_both_rules": (
        "\nBoth rules fired together: a stronger signal than "
        "usual, but not measured separately in the backtest"),
    "bot_setup": (
        "SETUP XAU/USD {direction} (paper)\n"
        "Rules fired: {rules}\n"
        "{confidence}\n"
        "Entry zone: {entry_low}–{entry_high}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:{risk_reward}\n"
        "Valid until: {valid_until}\n"
        "Invalidation: {invalidation}\n"
        "Note: the strategy is not proven to win; this is forward "
        "evidence collection, not financial advice."),
    "whale_long_crowd": "crowded long and still adding",
    "whale_short_crowd": "crowded short and still adding",
    "whale_setup": (
        "SETUP XAU/USD {direction} (paper, {label} version, "
        "experimental)\n"
        "Candidate: whale_fade_donchian\n"
        "The whale: large funds are {crowd}, per the "
        "{report_date} positioning report (net {net}, {change} "
        "over 4 weeks). This version deliberately takes the other "
        "side when whale positioning is crowded.\n"
        "{fixed_sl_note}\n"
        "Entry around: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:1.5, valid until the end of the server day\n"
        "The {label} version has its own portfolio, starting at "
        "$10, under realistic broker rules with a 0.01 minimum "
        "lot. This is forward evidence collection, not financial "
        "advice."),
    "rr_default": "1:1.5",
    "rr_bollinger": "1:1",
    "hourly_meta": (
        "SETUP XAU/USD {direction} (paper)\n"
        "Candidate: {candidate} (signal {reason})\n"
        "Model confidence: {prob} chance this trade wins, per the "
        "model. {fixed_sl_note}\n"
        "Entry around: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward {rr}, valid until the end of the server day\n"
        "Note: the strategy is not proven to win; this is forward "
        "evidence collection, not financial advice."),
    "lower_news_history": (
        "This setup passed the news filter: the entry is outside "
        "major US release windows, and this version closes "
        "positions before the next major release.\n"
        "AI analysis: {prob} chance a trade like this wins, "
        "judged from similar past setups. The AI does not know "
        "whether take profit will be hit.\n"
        "{fixed_sl_note}. The news filter itself is not proven to "
        "help; that is what is being tested.\n"),
    "lower_next_event": (
        "Next major release: {name}, {when} {tz_label}.\n"),
    "lower_calendar_stale": (
        "Note: the news calendar is near the end of its coverage, "
        "so this filter may miss releases that are not recorded "
        "yet.\n"),
    "lower_ai_history": (
        "AI analysis: {prob} chance a trade like this wins, "
        "judged from similar past setups. The AI does not know "
        "whether take profit will be hit.\n"
        "{fixed_sl_note}\n"),
    "lower_raw_history": (
        "Fixed 52.5 pip stop loss. Historical record at this "
        "stop: won {win_rate}% of {n_trades} backtest trades "
        "2014-2023, averaging {expectancy}R per trade (negative, "
        "not proven to win)\n"),
    "lower_setup": (
        "SETUP XAU/USD {direction} (paper, {label} version, "
        "experimental)\n"
        "Candidate: {candidate}\n"
        "{history}"
        "Entry around: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:{risk_reward}, valid until the end of the "
        "server day\n"
        "The {label} version has its own portfolio, starting at "
        "$10, under realistic broker rules with a 0.01 minimum "
        "lot. This is forward evidence collection, not financial "
        "advice."),
    "compact_title": "🟡 XAU/USD | NEW SETUP (paper)",
    "compact_valid": "Valid: end of server day",
    "compact_risk": "Risk",
    "compact_opposite": "LONG & SHORT opened at the same price",
    "compact_negative": "All backtests NEGATIVE",
    "compact_no_backtest": "No fixed-stop backtest yet for AI/news candidates",
    "compact_footer": "Paper, not proven to win, not financial advice",
    "compact_wiped": "Balance wiped out at {price}, BEFORE SL {sl} is touched",
    "compact_ai": "AI {prob}",
    "compact_news": "AI {prob} + news filter",
    "compact_strategy": "Strategy",
    "compact_win": "Win",
    "compact_trades": "Trades",
    "compact_fixed_sl": "Fixed 52.5 pip stop loss",
    "compact_ai_note": "AI judges similar past setups, does not know if take profit will be hit",
    "compact_news_event": "Passed the news filter, next release {name} {when} {tz}",
    "compact_calendar_stale": "News calendar nearly expired, filter may miss a release",
    "compact_unproven": "No fixed-stop backtest yet, unproven",
    "compact_margin": "Margin not modeled, do not copy with real money",
    "compact_daily_control": "Daily control, against yesterday's direction",
    "compact_whale_note": "Whales {crowd}, report {report_date}, net {net}, changed {change} in 4 weeks, this version fades that crowd",
    "compact_rules": "Rules fired: {rules}",
    "daily_title": "📕 XAU/USD RESULTS (paper)",
    "daily_none": "No trades settled today",
    "daily_alllose": "All {direction} lost ({n} trades, {pnl})",
    "daily_summary": "{n} trades settled, {wins} wins, result {pnl}",
    "daily_version": "Version",
    "daily_entry": "Entry",
    "daily_result": "Result",
    "daily_trade": "Trades",
    "daily_win": "Wins",
    "daily_balance": "Balance",
    "daily_total": "Total",
    "daily_capital": "Capital",
    "daily_dead": "💀 = stop-out / balance wiped out, version stopped",
    "daily_pending": "{pending} trades cannot be judged yet, data incomplete",
    "daily_footer": "⚠️ Paper, not proven to win, margin not modeled, not financial advice",
    "daily_totals": "Total balance {balance} from total capital {capital}",
    "daily_lot": "Lot",
    "daily_pips": "Pips",
    "daily_cost": "Spread 0.20 + slippage 0.05 per side already deducted",
    "lot_line": (
        "Lot: {lot} lot (risk to stop loss {risk_money}, "
        "{risk_pct}% of balance; the balance is wiped out if price "
        "moves against the position to {stop_out_price})"),
    "lot_line_covered": (
        ", stop loss is reached before the balance runs out"),
    "hit_message": (
        "{label} version setup hit {name} (paper)\n"
        "Candidate: {candidate} {direction}, entry {entry}, "
        "{name} {level}\n"
        "Approximate result: {pips} pips, {result_r}R, "
        "{sign}{money}"),
    "hit_both": (
        "One candle touched both take profit and the adverse "
        "level; counted as the adverse level, matching official "
        "settlement."),
    "hit_footer": "The official result is in the market close report.",
    "counts": (
        "{n} trades, won {wins}{rate}, lost {losses}{draw_text}, "
        "total {total_r}R"),
    "counts_draw": ", drew {draws}",
    "settle_title": "XAU/USD paper statistics, market close {day}",
    "settle_lot_today": " Lot today: {shown} lot.",
    "settle_dead": (
        " Status: exhausted; this version has stopped and takes "
        "no new setups."),
    "settle_version": (
        "{label} version: today {counts_today}, {pips} pips "
        "today, result today {sign}{pnl}.{lot_text} Portfolio "
        "{start} to {equity} ({change_sign}{change}).{dead_text} "
        "Total since start: {counts_total}."),
    "settle_pending": (
        "{pending} trades cannot be judged yet because later "
        "price data is incomplete."),
    "settle_footer": (
        "Each version has its own simulated portfolio, starting "
        "at {start} toward a {target} target, under realistic "
        "broker rules: 0.01 minimum lot in 0.01 steps, 20% target "
        "risk per setup but the minimum lot can push real risk "
        "far above that, and positions are force-closed when the "
        "floating loss wipes out the balance (stop-out). Costs of "
        "0.20 spread plus 0.05 slippage per side are already "
        "deducted. 1R means profit or loss equal to the entry to "
        "stop loss distance, and 1 pip means gold moved 0.10 "
        "dollars. This is paper trading, not real money."),
    "loss_title": "Weekly review of losing trades (paper):",
    "loss_empty": (
        "No losing trades this week, so there is nothing to "
        "review."),
    "loss_names_item": "version {label} {candidate}",
    "loss_group": (
        "- {day_name} {date}: {names}: {direction} entry "
        "{entry}, lost {money}. Cause: {explain}"),
    "loss_group_note": (
        "  Note: these {n} trades share an entry and direction, "
        "so they are one market move and count as 1 event, "
        "not {n}."),
    "loss_pattern": (
        "Recurring pattern so far: of {events} unique losing "
        "events since this review started, the most common cause "
        "is {label}, {count} times ({share})."),
    "loss_threshold": (
        "That cause has reached the evidence threshold. Next "
        "step: build a separate improved paper version, keep the "
        "old version running as the comparison, and ask the owner "
        "before the improved version starts."),
    "loss_update_rule": (
        "Update rule: a strategy is not changed this week just "
        "because it lost this week, since flipping direction to "
        "follow last week usually chases a move that already "
        "happened. Every loss is recorded and its cause counted. "
        "When one cause repeats in at least 10 unique events, at "
        "least 40% of all unique losing events, with at least 20 "
        "unique losing events in total, that cause earns a "
        "separate improved paper version while the old version "
        "keeps running as the comparison."),
    "loss_midweek": (
        "The next weekly loss review is at the end of the market "
        "week, in the Saturday report."),
    "explain_when_minutes": "about {minutes} minutes after entry",
    "explain_when_soon": "soon after entry",
    "explain_favorable": "moved {mfe} pips in favor",
    "explain_barely": "barely moved in favor",
    "explain_moved_up": "rose",
    "explain_moved_down": "fell",
    "explain_stop_out": (
        "the balance ran out before the stop loss was reached. "
        "An adverse move of {adverse} pips was enough to wipe it "
        "out, because the 0.01 minimum lot is too large for this "
        "version's balance. That is a position-size lesson, not "
        "proof the signal pointed the wrong way."),
    "explain_false_stop": (
        "the stop loss was hit first, then price reached the "
        "target later the same day. The direction was right in "
        "the end; the stop was too close or the entry too early. "
        "Before the stop, price {favorable}."),
    "explain_near_tp_reversal": (
        "price nearly reached the target, moving {mfe} pips of "
        "the {target_pips} pip target, then reversed into the "
        "stop loss. The target may have been too far for that "
        "day's move."),
    "explain_gave_back": (
        "price {favorable}, then reversed into the stop loss. "
        "The first move did not continue."),
    "explain_wrong_direction_against_day": (
        "the direction was wrong and fought the day's move. "
        "Price only {favorable}, then moved against the position "
        "into the stop loss {when}. Gold {moved} {day_move} pips "
        "that day, so this {direction} fought the day's current. "
        "Price never reached the target after the stop, so this "
        "was not just a stop that was too tight."),
    "explain_wrong_direction": (
        "the direction was wrong from the start. Price only "
        "{favorable}, then moved against the position into the "
        "stop loss {when}, and never reached the target "
        "afterwards. Price did not follow the signal."),
    "explain_no_follow_through": (
        "price never reached the target and the trade closed at "
        "a loss at market close. Price {favorable}, but the move "
        "was not large enough before the day ended."),
    "explain_news_exit": (
        "the news version closed the position before a major "
        "announcement while it was losing. Price {favorable}."),
    "explain_reversal": (
        "price reversed after entry. Price {favorable} before "
        "the stop loss {when}."),
}
