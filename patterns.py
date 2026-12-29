"""Cheatsheet chart-pattern detection, frozen definitions.

Same 18 shapes and rules as the research test that scored
0 of 72 cells; copied unchanged so the live filter judges
patterns exactly as the backtest did. A swing is only known
two bars later, and callers must respect that.
"""

from __future__ import annotations

import bisect

import numpy as np


SHAPES = [
    "bull_flag", "bear_flag", "bull_pennant", "bear_pennant",
    "falling_wedge", "rising_wedge",
    "ascending_triangle", "descending_triangle",
    "symmetrical_triangle_bull", "symmetrical_triangle_bear",
    "bullish_rectangle", "bearish_rectangle",
    "cup_and_handle", "inverse_cup_and_handle",
    "head_and_shoulders", "inverse_head_and_shoulders",
    "double_top", "double_bottom",
]


def swings(high, low):
    """Fractal-2 swing points: (bar index, price, +1 high / -1 low).

    A swing at bar j is only known at bar j+2; callers must respect that.
    """
    out = []
    for j in range(2, len(high) - 2):
        if high[j] == max(high[j - 2:j + 3]) and high[j] > high[j - 1] \
                and high[j] > high[j + 1]:
            out.append((j, float(high[j]), 1))
        if low[j] == min(low[j - 2:j + 3]) and low[j] < low[j - 1] \
                and low[j] < low[j + 1]:
            out.append((j, float(low[j]), -1))
    return out


def alternating(points):
    """Compress consecutive same-type swings, keeping the extreme."""
    out = []
    for idx, price, kind in points:
        if out and out[-1][2] == kind:
            prev = out[-1]
            if (kind == 1 and price > prev[1]) or \
                    (kind == -1 and price < prev[1]):
                out[-1] = (idx, price, kind)
        else:
            out.append((idx, price, kind))
    return out


def fit_line(points):
    """Least-squares line over swing points; returns (slope, intercept)."""
    x = np.array([p[0] for p in points], dtype=float)
    y = np.array([p[1] for p in points], dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    return float(slope), float(intercept)


def detect_patterns(bars, window=64):
    """Return {shape: [(breakout_idx, cheatsheet_direction), ...]}."""
    high = bars["High"].to_numpy()
    low = bars["Low"].to_numpy()
    close = bars["Close"].to_numpy()
    atr = bars["atr_14"].to_numpy()
    hours = bars["hour_server"].to_numpy()
    years = bars["ts_server"].dt.year.to_numpy()
    points = swings(high, low)
    point_idx = [p[0] for p in points]
    events = {shape: [] for shape in SHAPES}
    impulse = window // 2
    consol = window // 4

    for i in range(window + impulse, len(bars)):
        if years[i] < 2014 or not 1 <= hours[i] <= 20:
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        # Swings inside the window, confirmed before the breakout bar.
        lo = bisect.bisect_left(point_idx, i - window)
        hi = bisect.bisect_right(point_idx, i - 3)
        seq = alternating(points[lo:hi])
        highs = [p for p in seq if p[2] == 1]
        lows = [p for p in seq if p[2] == -1]
        up_break = lambda level: close[i] > level >= close[i - 1]  # noqa: E731
        down_break = lambda level: close[i] < level <= close[i - 1]  # noqa: E731

        # --- double top/bottom and head & shoulders from swing tails ---
        if len(seq) >= 3:
            (i1, p1, k1), (_, p2, _), (_, p3, k3) = seq[-3], seq[-2], seq[-1]
            if k1 == k3 == -1 and abs(p1 - p3) <= 0.5 * a \
                    and p2 - max(p1, p3) >= 1.0 * a and up_break(p2):
                events["double_bottom"].append((i, 1))
            if k1 == k3 == 1 and abs(p1 - p3) <= 0.5 * a \
                    and min(p1, p3) - p2 >= 1.0 * a and down_break(p2):
                events["double_top"].append((i, -1))
        if len(seq) >= 5:
            tail = seq[-5:]
            kinds = [p[2] for p in tail]
            prices = [p[1] for p in tail]
            if kinds == [-1, 1, -1, 1, -1]:
                left, head, right = prices[0], prices[2], prices[4]
                neck = max(prices[1], prices[3])
                if head <= min(left, right) - 0.5 * a \
                        and abs(left - right) <= 0.75 * a \
                        and neck - max(left, right) >= 1.0 * a \
                        and up_break(neck):
                    events["inverse_head_and_shoulders"].append((i, 1))
            if kinds == [1, -1, 1, -1, 1]:
                left, head, right = prices[0], prices[2], prices[4]
                neck = min(prices[1], prices[3])
                if head >= max(left, right) + 0.5 * a \
                        and abs(left - right) <= 0.75 * a \
                        and min(left, right) - neck >= 1.0 * a \
                        and down_break(neck):
                    events["head_and_shoulders"].append((i, -1))

        # --- cup & handle from closes ---
        seg = close[i - window:i]
        third = window // 3
        bottom_rel = third + int(np.argmin(seg[third:2 * third]))
        bottom = seg[bottom_rel]
        rim_left = seg[:bottom_rel].max()
        right_seg = seg[bottom_rel:-8]
        if len(right_seg):
            rim_right = right_seg.max()
            depth = min(rim_left, rim_right) - bottom
            handle_low = seg[-8:].min()
            if abs(rim_left - rim_right) <= 0.5 * a and depth >= 2 * a \
                    and handle_low >= rim_right - 0.5 * depth \
                    and handle_low > bottom and up_break(rim_right):
                events["cup_and_handle"].append((i, 1))
        top_rel = third + int(np.argmax(seg[third:2 * third]))
        top = seg[top_rel]
        rim_left_d = seg[:top_rel].min()
        right_seg_d = seg[top_rel:-8]
        if len(right_seg_d):
            rim_right_d = right_seg_d.min()
            depth_d = top - max(rim_left_d, rim_right_d)
            handle_high = seg[-8:].max()
            if abs(rim_left_d - rim_right_d) <= 0.5 * a \
                    and depth_d >= 2 * a \
                    and handle_high <= rim_right_d + 0.5 * depth_d \
                    and handle_high < top and down_break(rim_right_d):
                events["inverse_cup_and_handle"].append((i, -1))

        # --- line patterns over the whole window ---
        prior_move = close[i - window] - close[i - window - impulse]
        if len(highs) >= 3 and len(lows) >= 3:
            s_up, b_up = fit_line(highs)
            s_dn, b_dn = fit_line(lows)
            su, sd = s_up / a, s_dn / a  # ATR per bar
            height_start = (s_up * (i - window) + b_up) \
                - (s_dn * (i - window) + b_dn)
            line_up = s_up * i + b_up
            line_up_prev = s_up * (i - 1) + b_up
            line_dn = s_dn * i + b_dn
            line_dn_prev = s_dn * (i - 1) + b_dn
            broke_up = close[i] > line_up and close[i - 1] <= line_up_prev
            broke_dn = close[i] < line_dn and close[i - 1] >= line_dn_prev
            tall = height_start >= 1.5 * a
            if tall and abs(su) <= 0.02 and sd >= 0.03 and broke_up:
                events["ascending_triangle"].append((i, 1))
            if tall and abs(sd) <= 0.02 and su <= -0.03 and broke_dn:
                events["descending_triangle"].append((i, -1))
            if tall and su <= -0.03 and sd >= 0.03:
                if prior_move >= 1.0 * a and broke_up:
                    events["symmetrical_triangle_bull"].append((i, 1))
                if prior_move <= -1.0 * a and broke_dn:
                    events["symmetrical_triangle_bear"].append((i, -1))
            if tall and su < 0 and sd < 0 and sd - su >= 0.02 and broke_up:
                events["falling_wedge"].append((i, 1))
            if tall and su > 0 and sd > 0 and su - sd >= 0.02 and broke_dn:
                events["rising_wedge"].append((i, -1))
            if tall and abs(su) <= 0.02 and abs(sd) <= 0.02:
                if prior_move >= 1.0 * a and broke_up:
                    events["bullish_rectangle"].append((i, 1))
                if prior_move <= -1.0 * a and broke_dn:
                    events["bearish_rectangle"].append((i, -1))

        # --- flag / pennant: impulse then short consolidation ---
        c_lo = bisect.bisect_left(point_idx, i - consol)
        c_seq = alternating(points[c_lo:hi])
        c_highs = [p for p in c_seq if p[2] == 1]
        c_lows = [p for p in c_seq if p[2] == -1]
        if len(c_highs) >= 2 and len(c_lows) >= 2:
            s_up, b_up = fit_line(c_highs)
            s_dn, b_dn = fit_line(c_lows)
            su, sd = s_up / a, s_dn / a
            broke_up = close[i] > s_up * i + b_up \
                and close[i - 1] <= s_up * (i - 1) + b_up
            broke_dn = close[i] < s_dn * i + b_dn \
                and close[i - 1] >= s_dn * (i - 1) + b_dn
            impulse_up = close[i - consol] - close[i - consol - impulse]
            impulse_dn = close[i - consol - impulse] - close[i - consol]
            if impulse_up >= 3 * a and broke_up:
                if -0.08 <= su <= 0 and -0.08 <= sd <= 0 \
                        and abs(su - sd) <= 0.02:
                    events["bull_flag"].append((i, 1))
                if su <= -0.03 and sd >= 0.03:
                    events["bull_pennant"].append((i, 1))
            if impulse_dn >= 3 * a and broke_dn:
                if 0 <= su <= 0.08 and 0 <= sd <= 0.08 \
                        and abs(su - sd) <= 0.02:
                    events["bear_flag"].append((i, -1))
                if su <= -0.03 and sd >= 0.03:
                    events["bear_pennant"].append((i, -1))
    return events

