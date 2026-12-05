"""
majors.py — "majors module": daily trend-following on BTC, ETH, SOL, BNB (research, not live).

Rules fixed on 2026-12-03 BEFORE any test:
  Direction  long only if close > SMA100; short only if close < SMA100
  Entry      daily close above the highest close of the previous 20 days (long) /
             below the lowest close of the previous 20 days (short) -> market order next open
  Stop       initial 2 x ATR(14) from entry; then trailing 3 x ATR behind the best close
             since entry (only ever tightens). Stop order: checked against every bar's low/high.
  Exit       stop only (no target, no time limit)
  Sizing     risk 1% of the sleeve per trade on the initial stop; one position per coin;
             total notional <= 3x sleeve
  Costs      taker 0.045% + 0.05% slippage each side, funding 0.03%/day (always paid)
"""
import numpy as np
import pandas as pd

import strategy_daily as S

COINS = ["BTC", "ETH", "SOL", "BNB"]


class M:
    TREND_SMA = 100
    BREAKOUT = 20
    ATR_N = 14
    INIT_STOP_ATR = 2.0
    TRAIL_ATR = 3.0
    RISK_PCT = 1.0
    MAX_LEVERAGE = 3.0
    TAKER_FEE_PCT = 0.045
    SLIPPAGE_PCT = 0.05
    FUNDING_PCT_PER_DAY = 0.03
    START_EQUITY = 1000.0
    LOCK_AT_ATR = None      # research option: once the best close is this many ATR in profit...
    LOCK_TRAIL_ATR = 1.5    # ...trail this many ATR behind the best close instead of TRAIL_ATR
    TP_PCT = None           # research option: take profit at +X% (limit), stop wins ties; re-entry on the next signal


def features(df):
    f = df.copy().reset_index(drop=True)
    f["sma"] = f["close"].rolling(M.TREND_SMA).mean()
    f["atr"] = S.atr(f, M.ATR_N)
    f["hi"] = f["close"].rolling(M.BREAKOUT).max().shift(1)
    f["lo"] = f["close"].rolling(M.BREAKOUT).min().shift(1)
    ok = f["sma"].notna() & f["hi"].notna()
    f["long_sig"] = ok & (f["close"] > f["sma"]) & (f["close"] > f["hi"])
    f["short_sig"] = ok & (f["close"] < f["sma"]) & (f["close"] < f["lo"])
    return f


def trail_dist(p, close, atr):
    """Trailing distance in ATR: normal 3 ATR; tighter once the trade is LOCK_AT_ATR in profit (profit lock)."""
    if not M.LOCK_AT_ATR or atr <= 0:
        return M.TRAIL_ATR
    best = max(p["best"], close) if p["side"] == "LONG" else min(p["best"], close)
    gain = (best - p["entry"]) if p["side"] == "LONG" else (p["entry"] - best)
    return M.LOCK_TRAIL_ATR if gain >= M.LOCK_AT_ATR * atr else M.TRAIL_ATR


def _pnl(pos, px, days):
    n, e = pos["notional"], pos["entry"]
    gross = n * ((px - e) / e if pos["side"] == "LONG" else (e - px) / e)
    cost = n * (M.TAKER_FEE_PCT + M.SLIPPAGE_PCT) / 100 + n * px / e * (M.TAKER_FEE_PCT + M.SLIPPAGE_PCT) / 100 \
        + n * M.FUNDING_PCT_PER_DAY / 100 * max(days, 1)
    net = gross - cost
    return net, net / n * 100, net / pos["risk_usd"]


def run(data, start_ms=None, end_ms=None, forced_entries=None):
    """Portfolio sim. forced_entries: optional list of (coin, side, signal_t) used by the random baseline."""
    feats = {c: features(data[c]) for c in COINS if c in data}
    cal = sorted(set().union(*[set(f["t"]) for f in feats.values()]))
    idx = {c: dict(zip(f["t"], range(len(f)))) for c, f in feats.items()}
    eq, pos, queued, trades, curve = M.START_EQUITY, {}, [], [], []
    forced = {}
    for c, side, t in (forced_entries or []):
        forced.setdefault(t, []).append((c, side))
    for t in cal:
        if end_ms is not None and t >= end_ms:
            break
        # entries queued at yesterday's close -> today's open
        for c, side, stop_dist in queued:
            if c in pos or t not in idx[c]:
                continue
            b = feats[c].iloc[idx[c][t]]
            e = float(b["open"])
            risk_usd = eq * M.RISK_PCT / 100
            n = min(risk_usd / (stop_dist / e), eq * M.MAX_LEVERAGE - sum(p["notional"] for p in pos.values()))
            if n < 10:
                continue
            stop = e - stop_dist if side == "LONG" else e + stop_dist
            pos[c] = {"side": side, "entry": e, "stop": stop, "notional": n, "risk_usd": n * stop_dist / e,
                      "best": e, "fill_t": t}
        queued = []
        unreal = 0.0
        for c in list(pos):
            if t not in idx[c]:
                continue
            p, b = pos[c], feats[c].iloc[idx[c][t]]
            hit = (b["low"] <= p["stop"]) if p["side"] == "LONG" else (b["high"] >= p["stop"])
            tp_px = None
            if not hit and M.TP_PCT and t != p["fill_t"]:
                if p["side"] == "LONG" and b["high"] >= p["entry"] * (1 + M.TP_PCT / 100):
                    tp_px = max(float(b["open"]), p["entry"] * (1 + M.TP_PCT / 100))
                elif p["side"] == "SHORT" and b["low"] <= p["entry"] * (1 - M.TP_PCT / 100):
                    tp_px = min(float(b["open"]), p["entry"] * (1 - M.TP_PCT / 100))
            if hit or tp_px is not None:
                if hit:
                    px = min(b["open"], p["stop"]) if p["side"] == "LONG" else max(b["open"], p["stop"])
                    if t == p["fill_t"]:
                        px = p["stop"]
                else:
                    px = tp_px
                days = int((t - p["fill_t"]) // S.DAY_MS)
                net, pct, r = _pnl(p, float(px), days)
                eq += net
                trades.append({"coin": c, "side": p["side"], "fill_t": p["fill_t"], "exit_t": t, "days": days,
                               "entry": p["entry"], "exit": float(px), "net_usd": net, "net_pct": pct, "r": r})
                del pos[c]
                continue
            # close: trail the stop (only tightens)
            cl, a = float(b["close"]), float(b["atr"])
            dist = trail_dist(p, cl, a)
            if p["side"] == "LONG":
                p["best"] = max(p["best"], cl)
                p["stop"] = max(p["stop"], p["best"] - dist * a)
                unreal += p["notional"] * (cl - p["entry"]) / p["entry"]
            else:
                p["best"] = min(p["best"], cl)
                p["stop"] = min(p["stop"], p["best"] + dist * a)
                unreal += p["notional"] * (p["entry"] - cl) / p["entry"]
        curve.append((t, eq + unreal))
        if start_ms is not None and t < start_ms:
            continue
        # new signals at today's close
        if forced_entries is None:
            for c, f in feats.items():
                if c in pos or t not in idx[c]:
                    continue
                row = f.iloc[idx[c][t]]
                if row["long_sig"] or row["short_sig"]:
                    queued.append((c, "LONG" if row["long_sig"] else "SHORT", M.INIT_STOP_ATR * float(row["atr"])))
        else:
            for c, side in forced.get(t, []):
                if c not in pos and t in idx[c]:
                    queued.append((c, side, M.INIT_STOP_ATR * float(feats[c].iloc[idx[c][t]]["atr"])))
    return pd.DataFrame(trades), pd.DataFrame(curve, columns=["t", "equity"]), feats


def random_baseline(data, trades, lo, hi, iters=40, seed=5):
    """Same number of trades per coin/side, random days that satisfy the trend filter, same exits."""
    rng = np.random.default_rng(seed)
    feats = {c: features(data[c]) for c in COINS if c in data}
    out = []
    for _ in range(iters):
        forced = []
        for (c, side), g in trades.groupby(["coin", "side"]):
            f = feats[c]
            trend = (f["close"] > f["sma"]) if side == "LONG" else (f["close"] < f["sma"])
            days = f.loc[trend & (f["t"] >= lo) & (f["t"] < hi), "t"].to_numpy()
            if len(days):
                forced += [(c, side, int(d)) for d in rng.choice(days, size=len(g), replace=False if len(days) >= len(g) else True)]
        tr, _, _ = run(data, start_ms=lo, end_ms=hi, forced_entries=forced)
        if len(tr):
            out.append(float(tr["net_pct"].mean()))
    return out
