#!/usr/bin/env python3
"""One-time test of SRRT v14 default rules on BTCUSDT (Binance spot). Research only: places no orders.
Pass mark (fixed 2027-01-01 before any result), per timeframe, in BOTH periods, at 0.10% cost per round trip:
 net R > 0; PF >= 1.3 recent and > 1.0 older; beats 95% of random-entry runs; >= 100 trades.
Older = 2020-01..2025-06, recent = 2025-07 onwards. No settings are tuned."""
import datetime as dt, io, sys, zipfile
import numpy as np, pandas as pd
from numba import njit
COSTS, MAIN, RUNS = (0.05, 0.10, 0.15), 0.10, 500
CUT = pd.Timestamp("2025-07-01", tz="UTC")

def load():
    import requests
    def get(kind, tag):
        u = f"https://data.binance.vision/data/spot/{kind}/klines/BTCUSDT/5m/BTCUSDT-5m-{tag}.zip"
        for a in range(3):
            try:
                r = requests.get(u, timeout=60)
                if r.status_code == 404: return None
                r.raise_for_status()
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    x = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=range(6))
                return x if str(x.iloc[0, 0]).isdigit() else x.iloc[1:]
            except requests.RequestException:
                if a == 2: raise
    out, d, today = [], dt.date(2020, 1, 1), dt.date.today()
    while d <= today:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        x = get("monthly", f"{d:%Y-%m}")
        if x is not None: out.append(x)
        else:
            print("no monthly file, using daily:", f"{d:%Y-%m}")
            while d < nxt and d < today:
                y = get("daily", f"{d:%Y-%m-%d}")
                if y is not None: out.append(y)
                else: print("MISSING", d)
                d += dt.timedelta(days=1)
        d = nxt
    df = pd.concat(out).astype(float); df.columns = ["t", "open", "high", "low", "close", "volume"]
    df["t"] = np.where(df.t > 1e14, df.t / 1000, df.t)
    df.index = pd.to_datetime(df.t, unit="ms", utc=True)
    return df[~df.index.duplicated()].sort_index()

def rma(x, n):
    out = np.full(len(x), np.nan); ok = np.flatnonzero(~np.isnan(x))
    s = ok[0] + n - 1; out[s] = x[ok[0]:s + 1].mean()
    for i in range(s + 1, len(x)): out[i] = (out[i-1] * (n-1) + x[i]) / n
    return out

def signals(df):
    h, l, c = (df[k].to_numpy() for k in ("high", "low", "close")); n = len(c)
    pc = np.r_[np.nan, c[:-1]]
    tr = np.fmax(h - l, np.fmax(abs(h - pc), abs(l - pc))); atr = rma(tr, 14)
    vr = atr / pd.Series(atr).rolling(50).mean().to_numpy()
    brick = atr * np.where(np.isnan(vr), 1, np.clip(vr, .6, 1.6))
    up, dn = np.r_[np.nan, np.diff(h)], np.r_[np.nan, -np.diff(l)]
    pdm = np.where(np.isnan(up), np.nan, np.where((up > dn) & (up > 0), up, 0))
    mdm = np.where(np.isnan(dn), np.nan, np.where((dn > up) & (dn > 0), dn, 0))
    t2 = tr.copy(); t2[0] = np.nan; tt = rma(t2, 14)
    p, m = 100 * rma(pdm, 14) / tt, 100 * rma(mdm, 14) / tt
    adx = 100 * rma(abs(p - m) / np.where(p + m == 0, 1, p + m), 14)
    hi = pd.Series(h).rolling(50).max().shift(1).to_numpy(); lo = pd.Series(l).rolling(50).min().shift(1).to_numpy()
    sig = np.zeros(n, np.int64); rc = np.nan; u = d = np.nan; dr = 1; leg = False
    for i in range(n):
        b, prc, old = brick[i], rc, dr
        if np.isnan(rc): rc = c[i]
        elif b > 0:
            if c[i] >= rc + b: rc += b * np.floor((c[i] - rc) / b)
            elif c[i] <= rc - b: rc -= b * np.floor((rc - c[i]) / b)
        ub, db = rc - 1.5 * b, rc + 1.5 * b
        if np.isnan(b): continue
        pu, pd_ = ub if np.isnan(u) else u, db if np.isnan(d) else d
        u = max(ub, pu) if prc > pu else ub
        d = min(db, pd_) if prc < pd_ else db
        if dr == -1 and rc > pd_: dr = 1
        elif dr == 1 and rc < pu: dr = -1
        if dr != old: leg = False
        if not leg and adx[i] >= 20:
            if dr == 1 and c[i] > hi[i]: sig[i] = 1; leg = True
            elif dr == -1 and c[i] < lo[i]: sig[i] = -1; leg = True
    return sig, atr

@njit(cache=False)
def trades(o, h, l, c, atr, sig):
    """Gross R and cost factor (entry/risk) per closed trade. Stop first; 50% at 1R, rest at 2R; close and reverse."""
    n = len(c); R = np.empty(n); K = np.empty(n); E = np.empty(n, np.int64); m = 0; d = 0; e = s = r = 0.0; half = False; b = 0
    for i in range(n):
        if d != 0:
            x = np.nan
            if (l[i] <= s if d == 1 else h[i] >= s): x = min(s, o[i]) if d == 1 else max(s, o[i])
            else:
                if (h[i] >= e + r if d == 1 else l[i] <= e - r): half = True
                if (h[i] >= e + 2*r if d == 1 else l[i] <= e - 2*r): x = e + 2*d*r
                elif sig[i] == -d: x = c[i]
            if not np.isnan(x):
                q = d * (x - e) / r; R[m] = .5 + .5*q if half else q; K[m] = e / r; E[m] = b; m += 1; d = 0
        if sig[i] != 0 and d == 0 and atr[i] > 0:
            d = sig[i]; e = c[i]; r = 5 * atr[i]; s = e - d*r; half = False; b = i
    return R[:m], K[:m], E[:m]

def stats(R, K, cost):
    x = R - cost / 100 * K; g, b = x[x > 0].sum(), -x[x <= 0].sum()
    return dict(n=len(x), win=100*(x > 0).mean(), avg=x.mean(), tot=x.sum(), pf=g / b if b else np.inf, dd=(np.maximum.accumulate(np.r_[0, x.cumsum()]) - np.r_[0, x.cumsum()]).max())

def main(df5):
    print(f"data {df5.index[0]} .. {df5.index[-1]}, {len(df5)} 5m candles, gaps: {(df5.index.to_series().diff() > pd.Timedelta('5min')).sum()}")
    rng = np.random.default_rng(14); agg = dict(open="first", high="max", low="min", close="last", volume="sum")
    for tf in ("5min", "15min", "1h"):
        df = df5 if tf == "5min" else df5.resample(tf).agg(agg).dropna()
        sig, atr = signals(df); A = [df[k].to_numpy() for k in ("open", "high", "low", "close")]; ok = []
        for name, m in (("older", df.index < CUT), ("recent", df.index >= CUT)):
            a = [v[m] for v in A]; at, sg = atr[m], sig[m]
            R, K, _ = trades(*a, at, sg); S = {k: stats(R, K, k) for k in COSTS}; z = S[MAIN]
            pos = np.flatnonzero(at > 0); ds = sg[sg != 0]; rnd = []
            for _ in range(RUNS):
                q = np.zeros(len(sg), np.int64); q[rng.choice(pos, len(ds), replace=False)] = rng.permutation(ds)
                a2, k2, _ = trades(*a, at, q); rnd.append(stats(a2, k2, MAIN)["avg"])
            beat = 100 * (z["avg"] > np.array(rnd)).mean()
            good = z["tot"] > 0 and (z["pf"] >= 1.3 if name == "recent" else z["pf"] > 1) and beat >= 95 and z["n"] >= 100
            ok.append(good); gross = stats(R, K, 0)
            print(f"{tf} {name}: n={z['n']} gross_avg={gross['avg']:+.3f}R cost_avg={MAIN/100*K.mean():.3f}R random_avg={np.mean(rnd):+.3f}R beats={beat:.0f}% {'PASS' if good else 'FAIL'}")
            for k in COSTS: print(f"   cost {k:.2f}%: win={S[k]['win']:.1f}% avg={S[k]['avg']:+.3f}R total={S[k]['tot']:+.1f}R PF={S[k]['pf']:.2f} maxDD={S[k]['dd']:.1f}R")
        R, K, E = trades(*A, atr, sig); yr = df.index.year.to_numpy()[E]; net = R - MAIN/100*K
        print("   by year:", " ".join(f"{y}:{net[yr==y].sum():+.0f}R/{(yr==y).sum()}" for y in np.unique(yr)))
        if tf == "5min":
            e = df.index[E] >= "2026-12-14"
            if e.any(): z = stats(R[e], K[e], .05); print(f"   chart check since 14 Dec 2026 at 0.05% (panel: 44 trades, 48%, -0.01R): {z['n']} trades, {z['win']:.0f}%, {z['avg']:+.2f}R")
        print(f"== {tf}: {'PASS' if all(ok) else 'FAIL'}\n")

if __name__ == "__main__": main(load())
