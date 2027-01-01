#!/usr/bin/env python3
"""SRRT repair test: same v14 entries, three pre-registered fixes. Research only, places no orders.
Fixes: slower candles (1h/4h/1d); let winners run (trail / exit on Renko flip) instead of TP 1R+2R; trade only with the daily SMA100 trend.
Protocol, fixed 2027-01-01 before any result: 18 variants, 8 coins pooled. Pick ONE on DEV (before 2025-07) by the highest t-value of
monthly R (>=150 DEV trades). Judge only that one on RECENT (2025-07 on). PASS = recent avg net R > 0, PF >= 1.3, >= 50 trades,
beats 95% of random-entry runs, at least 5 of 8 coins positive.
Costs: 0.10% round trip + 0.03% per day held (funding). Caveat: RECENT was already seen for v14 on BTC and for the majors module."""
import concurrent.futures as cf, datetime as dt, io, zipfile
import numpy as np, pandas as pd
from numba import njit
from srrt_v14_btc import rma
COINS = ["BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "LINK", "DOGE"]
CUT = pd.Timestamp("2025-07-01", tz="UTC"); COST, FUND, RUNS = .10, .03, 300
TFS = {"1h": 1/24, "4h": 1/6, "1D": 1.0}; EXITS = ["v14 TP", "trail", "flip"]; FILT = ["none", "daily trend"]

def load(coin):
    import requests
    def get(kind, tag):
        u = f"https://data.binance.vision/data/spot/{kind}/klines/{coin}USDT/1h/{coin}USDT-1h-{tag}.zip"
        for a in range(4):
            try:
                r = requests.get(u, timeout=60)
                if r.status_code == 404: return None
                r.raise_for_status()
                with zipfile.ZipFile(io.BytesIO(r.content)) as z: x = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=range(6))
                return x if str(x.iloc[0, 0]).isdigit() else x.iloc[1:]
            except requests.RequestException:
                if a == 3: raise
    today = dt.date.today(); ms = [p.strftime("%Y-%m") for p in pd.period_range("2020-01", today, freq="M")]
    with cf.ThreadPoolExecutor(8) as ex: got = dict(zip(ms, ex.map(lambda m: get("monthly", m), ms)))
    out = [x for x in got.values() if x is not None]
    for m in ms[-2:]:
        if got[m] is None:
            for d in pd.date_range(m + "-01", periods=pd.Period(m).days_in_month):
                if d.date() < today:
                    y = get("daily", d.strftime("%Y-%m-%d"))
                    if y is not None: out.append(y)
    df = pd.concat(out).astype(float); df.columns = ["t", "open", "high", "low", "close", "volume"]
    df.index = pd.to_datetime(np.where(df.t > 1e14, df.t / 1000, df.t), unit="ms", utc=True)
    return df[~df.index.duplicated()].sort_index()

def signals(df):
    """v14 default entries; also returns the Renko direction."""
    h, l, c = (df[k].to_numpy() for k in ("high", "low", "close")); n = len(c); pc = np.r_[np.nan, c[:-1]]
    tr = np.fmax(h - l, np.fmax(abs(h - pc), abs(l - pc))); atr = rma(tr, 14); vr = atr / pd.Series(atr).rolling(50).mean().to_numpy()
    brick = atr * np.where(np.isnan(vr), 1, np.clip(vr, .6, 1.6)); up, dn = np.r_[np.nan, np.diff(h)], np.r_[np.nan, -np.diff(l)]
    pdm = np.where(np.isnan(up), np.nan, np.where((up > dn) & (up > 0), up, 0)); mdm = np.where(np.isnan(dn), np.nan, np.where((dn > up) & (dn > 0), dn, 0))
    t2 = tr.copy(); t2[0] = np.nan; tt = rma(t2, 14); p, m = 100 * rma(pdm, 14) / tt, 100 * rma(mdm, 14) / tt
    adx = 100 * rma(abs(p - m) / np.where(p + m == 0, 1, p + m), 14)
    hi = pd.Series(h).rolling(50).max().shift(1).to_numpy(); lo = pd.Series(l).rolling(50).min().shift(1).to_numpy()
    return (*core(c, brick, adx, hi, lo), atr)

@njit
def core(c, brick, adx, hi, lo):
    n = len(c); sig = np.zeros(n, np.int64); D = np.ones(n, np.int64); rc = c[0]; u = d = np.nan; dr = 1; leg = False
    for i in range(1, n):
        b = brick[i]; prc = rc; old = dr
        if np.isnan(b): continue
        if c[i] >= rc + b: rc += b * np.floor((c[i] - rc) / b)
        elif c[i] <= rc - b: rc -= b * np.floor((rc - c[i]) / b)
        ub = rc - 1.5*b; db = rc + 1.5*b; pu = ub if np.isnan(u) else u; pd_ = db if np.isnan(d) else d
        u = max(ub, pu) if prc > pu else ub; d = min(db, pd_) if prc < pd_ else db
        if dr == -1 and rc > pd_: dr = 1
        elif dr == 1 and rc < pu: dr = -1
        if dr != old: leg = False
        if not leg and adx[i] >= 20:
            if dr == 1 and c[i] > hi[i]: sig[i] = 1; leg = True
            elif dr == -1 and c[i] < lo[i]: sig[i] = -1; leg = True
        D[i] = dr
    return sig, D

@njit
def trades(o, h, l, c, atr, sig, D, mode, days):
    """Net R per trade. mode 0 = v14 targets, 1 = 5 ATR trail behind best close, 2 = exit when the Renko trend flips."""
    n = len(c); R = np.empty(n); E = np.empty(n, np.int64); m = 0; d = 0; e = s = r = 0.0; half = False; b = 0
    for i in range(n):
        if d != 0:
            x = np.nan
            if (l[i] <= s if d == 1 else h[i] >= s): x = min(s, o[i]) if d == 1 else max(s, o[i])
            elif mode == 0 and (h[i] >= e + 2*r if d == 1 else l[i] <= e - 2*r): x = e + 2*d*r; half = True
            else:
                if mode == 0 and (h[i] >= e + r if d == 1 else l[i] <= e - r): half = True
                if sig[i] == -d or (mode == 2 and D[i] == -d): x = c[i]
                elif mode == 1: s = max(s, c[i] - r) if d == 1 else min(s, c[i] + r)
            if i == n - 1 and np.isnan(x): x = c[i]          # still open at the period end: value it at the last close
            if not np.isnan(x):
                q = d * (x - e) / r; R[m] = (.5 + .5*q if half else q) - (COST + FUND * (i - b) * days) / 100 * e / r; E[m] = b; m += 1; d = 0
        if sig[i] != 0 and d == 0 and atr[i] > 0 and i < n - 1:
            d = sig[i]; e = c[i]; r = 5 * atr[i]; s = e - d*r; half = False; b = i
    return R[:m], E[:m]

def pf(x): return x[x > 0].sum() / max(-x[x <= 0].sum(), 1e-9)
def tval(x, mon):
    g = pd.Series(x).groupby(mon).sum(); return g.mean() / g.std() * len(g) ** .5 if len(g) > 2 else np.nan

def main(data):
    P = {}
    for coin, df in data.items():
        dc = df.close.resample("1D").last(); tr_ = np.sign(dc - dc.rolling(100).mean()); tr_.index += pd.Timedelta("1D")   # known only after the daily close
        for tf in TFS:
            x = df.resample(tf).agg(dict(open="first", high="max", low="min", close="last")).dropna(); sig, D, atr = signals(x)
            known = tr_.reindex(x.index + pd.Timedelta(days=TFS[tf]), method="ffill").to_numpy()
            P[coin, tf] = ([x[k].to_numpy() for k in ("open", "high", "low", "close")], atr, {"none": sig, "daily trend": np.where(sig == known, sig, 0)}, D, x.index)
    def run(v, per, rng=None):
        tf, ex, fl = v; rs, mons, cs = [], [], []
        for coin in data:
            A, atr, S, D, ix = P[coin, tf]; m = (ix < CUT) if per == "dev" else (ix >= CUT); s = S[fl][m]
            if rng is not None:
                pos = np.flatnonzero(atr[m] > 0); ds = s[s != 0]; s = np.zeros(len(s), np.int64)
                if len(ds): s[rng.choice(pos, len(ds), replace=False)] = rng.permutation(ds)
            r, e = trades(*[a[m] for a in A], atr[m], s, D[m], EXITS.index(ex), TFS[tf])
            rs.append(r); mons += list(ix[m][e].strftime("%Y-%m")); cs += [coin] * len(r)
        return np.concatenate(rs), np.array(mons), np.array(cs)
    print("DEV (before 2025-07), all 18 variants"); best = None
    for tf in TFS:
        for ex in EXITS:
            for fl in FILT:
                v = (tf, ex, fl); x, mo, cs = run(v, "dev"); t = tval(x, mo); print(f"  {tf:3} {ex:6} {fl:11} n={len(x):5} win={100*(x>0).mean():4.1f}% avg={x.mean():+.3f}R PF={pf(x):.2f} t={t:+.2f}")
                if len(x) >= 150 and (best is None or t > best[0]): best = (t, v)
    v = best[1]; print("\nCHOSEN on DEV only:", v); rng = np.random.default_rng(7)
    for per in ("dev", "recent"):
        x, mo, cs = run(v, per); q = np.array([run(v, per, rng)[0].mean() for _ in range(RUNS)]); beat = 100 * (x.mean() > q).mean()
        g = pd.DataFrame(dict(x=x, m=mo)).groupby("m").x.agg(["sum", "count"]).to_numpy(); k = g[rng.integers(0, len(g), (4000, len(g)))].sum(1); bs = k[:, 0] / k[:, 1]
        per_c = pd.Series(x).groupby(cs).agg(["count", "mean"]); eq = np.r_[0, x.cumsum()]
        print(f"{per}: n={len(x)} win={100*(x>0).mean():.1f}% avg={x.mean():+.3f}R total={x.sum():+.1f}R PF={pf(x):.2f} t={tval(x, mo):+.2f} random={q.mean():+.3f}R beats={beat:.0f}% 90%range=[{np.quantile(bs,.05):+.2f},{np.quantile(bs,.95):+.2f}] top3share={np.sort(x)[-3:].sum():.1f}R")
        print("   coins:", " ".join(f"{c}:{a['mean']:+.2f}/{int(a['count'])}" for c, a in per_c.iterrows())); yr = pd.Series(x).groupby([m[:4] for m in mo]).sum(); print("   years:", " ".join(f"{y}:{r:+.0f}R" for y, r in yr.items()))
    ok = x.mean() > 0 and pf(x) >= 1.3 and len(x) >= 50 and beat >= 95 and (per_c["mean"] > 0).sum() >= 5
    print("== VERDICT:", "PASS" if ok else "FAIL"); base, _, _ = run(("1h", "v14 TP", "none"), "recent"); print(f"v14 rules on 1h, recent, same coins: avg={base.mean():+.3f}R PF={pf(base):.2f}")

if __name__ == "__main__": main({c: load(c) for c in COINS})
