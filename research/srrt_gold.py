#!/usr/bin/env python3
"""
Backtest of the SRRT v5 Pine indicator's BUY/SELL + ENTRY/SL/TP rules (Renko trend engine), replicated in Python.
Data: Binance PAXGUSDT klines (PAXG = 1:1 gold token) from data.binance.vision; weekend bars removed (gold hours).
Rules mirror the Pine code: ATR14 (RMA), adaptive brick = ATR * clip(ATR/SMA50(ATR), 0.6, 1.6), Renko close rc,
trend band 1.5 x brick, dir flip -> raw signal on the confirmed bar; chop filter CI(14) < 50; ADX(14) >= 20.
Trade: entry = signal close; SL = trend line, at least 0.5 ATR away; TP = 1/2/3 R; SL checked first in a bar;
an opposite RAW signal (or a new filtered signal) closes the trade at that bar's close.
Pre-registered: dev 2021-2024, judged 2025-2026; pass = judged avg R > 0 after 0.03% costs, PF >= 1.2,
beats 95% of random-entry runs (same count/direction, same SL/TP construction).
"""
import io, os, sys, zipfile, json, datetime as dt
import numpy as np, pandas as pd, requests

SYM, CACHE, OUT = "PAXGUSDT", "srrt_cache", "backtest_results/srrt_gold"
COSTS = (0.03, 0.06)            # % of price per round trip
CUT = pd.Timestamp("2025-01-01", tz="UTC")


def load(tf):
    os.makedirs(CACHE, exist_ok=True)
    frames, d = [], dt.date(2020, 9, 1)
    today = dt.date.today()
    while d < today.replace(day=1):
        f = f"{CACHE}/{SYM}-{tf}-{d:%Y-%m}.csv"
        if not os.path.exists(f):
            url = f"https://data.binance.vision/data/spot/monthly/klines/{SYM}/{tf}/{SYM}-{tf}-{d:%Y-%m}.zip"
            r = requests.get(url, timeout=60)
            if r.status_code == 200:
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    open(f, "wb").write(z.read(z.namelist()[0]))
            else:
                print("missing", url, r.status_code)
        if os.path.exists(f):
            x = pd.read_csv(f, header=None, usecols=range(6))
            if not str(x.iloc[0, 0]).isdigit():
                x = x.iloc[1:]
            frames.append(x)
        d = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    df = pd.concat(frames).astype(float)
    df.columns = ["t", "open", "high", "low", "close", "volume"]
    df["t"] = np.where(df["t"] > 1e14, df["t"] / 1000, df["t"])          # 2025+ files use microseconds
    df["ts"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    wd, h = df.ts.dt.weekday, df.ts.dt.hour
    weekend = (wd == 5) | ((wd == 4) & (h >= 21)) | ((wd == 6) & (h < 22))
    return df[~weekend].reset_index(drop=True)


def rma(x, n):
    out = np.full(len(x), np.nan); s = np.nan; cnt = 0; acc = 0.0
    for i, v in enumerate(x):
        if np.isnan(v): continue
        if np.isnan(s):
            acc += v; cnt += 1
            if cnt == n: s = acc / n; out[i] = s
        else:
            s = (s * (n - 1) + v) / n; out[i] = s
    return out


def signals(df, use_chop=True, use_adx=True, adx_min=20.0):
    o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    n = len(c)
    pc = np.r_[np.nan, c[:-1]]
    tr = np.where(np.isnan(pc), h - l, np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)]))
    atr = rma(tr, 14)
    vr = atr / pd.Series(atr).rolling(50).mean().to_numpy()
    k = np.where(np.isnan(vr), 1.0, np.clip(vr, 0.6, 1.6))
    brick = atr * k
    rc = np.full(n, np.nan); upT = np.full(n, np.nan); dnT = np.full(n, np.nan); dirr = np.ones(n, int)
    r = np.nan; d = 1
    for i in range(n):
        b = brick[i]
        if np.isnan(r): r = c[i]
        elif not np.isnan(b) and b > 0:
            if c[i] >= r + b: r += b * np.floor((c[i] - r) / b)
            elif c[i] <= r - b: r -= b * np.floor((r - c[i]) / b)
        rc[i] = r
        upB, dnB = r - 1.5 * b, r + 1.5 * b
        if not np.isnan(upB):
            pu = upT[i - 1] if i > 0 and not np.isnan(upT[i - 1]) else upB
            pd_ = dnT[i - 1] if i > 0 and not np.isnan(dnT[i - 1]) else dnB
            rp = rc[i - 1] if i > 0 else np.nan
            upT[i] = max(upB, pu) if (not np.isnan(rp) and rp > pu) else upB
            dnT[i] = min(dnB, pd_) if (not np.isnan(rp) and rp < pd_) else dnB
            if d == -1 and r > pd_: d = 1
            elif d == 1 and r < pu: d = -1
        dirr[i] = d
    st = np.where(dirr == 1, upT, dnT)
    prev = np.r_[1, dirr[:-1]]
    rawUp, rawDn = (dirr == 1) & (prev == -1), (dirr == -1) & (prev == 1)
    # ADX (Wilder)
    up, dn = h - np.r_[np.nan, h[:-1]], np.r_[np.nan, l[:-1]] - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pdm[0] = mdm[0] = np.nan
    atr_d = rma(tr, 14); pdi = 100 * rma(pdm, 14) / atr_d; mdi = 100 * rma(mdm, 14) / atr_d
    dx = 100 * np.abs(pdi - mdi) / np.where(pdi + mdi == 0, np.nan, pdi + mdi)
    adx = rma(dx, 14)
    rng = pd.Series(h).rolling(14).max() - pd.Series(l).rolling(14).min()
    ci = (100 * np.log10(pd.Series(tr).rolling(14).sum() / rng.replace(0, np.nan)) / np.log10(14)).to_numpy()
    ok = np.ones(n, bool)
    if use_chop: ok &= ci < 50
    if use_adx: ok &= adx >= adx_min
    return dict(o=o, h=h, l=l, c=c, atr=atr, st=st, rawUp=rawUp, rawDn=rawDn, buy=rawUp & ok, sell=rawDn & ok)


def simulate(S, entries=None):
    """Returns per-trade dict with R results for each exit scheme (before costs) + risk %."""
    h, l, c, atr, st = S["h"], S["l"], S["c"], S["atr"], S["st"]
    n = len(c)
    sig = entries if entries is not None else [(i, 1 if S["buy"][i] else -1) for i in np.where(S["buy"] | S["sell"])[0]]
    nxt = {i: d for i, d in sig}
    order = sorted(nxt)
    trades = []
    for j, i in enumerate(order):
        d = nxt[i]
        if np.isnan(atr[i]) or np.isnan(st[i]): continue
        e = c[i]
        sl = min(st[i], e - 0.5 * atr[i]) if d == 1 else max(st[i], e + 0.5 * atr[i])
        rk = abs(e - sl)
        if rk <= 0: continue
        end = order[j + 1] if j + 1 < len(order) else n - 1    # next filtered signal ends the trade
        res = {"S_TP1": None, "S_TP2": None, "S_TP3": None, "S_THIRDS": None, "S_TREND": None}
        thirds, hit = 0.0, [False, False, False]
        for k in range(i + 1, end + 1):
            slhit = l[k] <= sl if d == 1 else h[k] >= sl
            rev = (S["rawDn"][k] if d == 1 else S["rawUp"][k]) or k == end
            if slhit:
                for key in res:
                    if res[key] is None: res[key] = -1.0
                if res["S_THIRDS"] == -1.0 and any(hit):
                    res["S_THIRDS"] = thirds - (3 - sum(hit)) / 3
                break
            for m, tp in enumerate((1, 2, 3)):
                lvl = e + d * tp * rk
                if not hit[m] and ((h[k] >= lvl) if d == 1 else (l[k] <= lvl)):
                    hit[m] = True; thirds += tp / 3
                    if res[f"S_TP{tp}"] is None: res[f"S_TP{tp}"] = float(tp)
            if all(hit) and res["S_THIRDS"] is None: res["S_THIRDS"] = thirds
            if rev:
                cr = d * (c[k] - e) / rk
                for key in res:
                    if res[key] is None:
                        res[key] = (thirds + (3 - sum(hit)) / 3 * cr) if key == "S_THIRDS" else cr
                break
        if any(v is None for v in res.values()): continue
        trades.append({"i": i, "dir": d, "entry": e, "risk_pct": rk / e * 100, "bars": k - i, **res})
    return pd.DataFrame(trades)


SCHEMES = ["S_TP1", "S_TP2", "S_TP3", "S_THIRDS", "S_TREND"]


def stats(t, scheme, cost):
    if len(t) == 0: return {}
    r = t[scheme] - cost / t["risk_pct"]
    w, ls = r[r > 0].sum(), -r[r <= 0].sum()
    return {"trades": len(t), "win_rate": round(100 * (r > 0).mean(), 1), "avg_R": round(r.mean(), 3),
            "total_R": round(r.sum(), 1), "PF": round(w / ls, 2) if ls > 0 else None}


def md(rows, cols):
    s = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    return s + "".join("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |\n" for r in rows)


def main():
    os.makedirs(OUT, exist_ok=True)
    rep = ["# SRRT v5 (Renko trend engine) backtest on gold — PAXGUSDT, weekends removed\n",
           f"Generated {pd.Timestamp.utcnow():%Y-%m-%d %H:%M} UTC. Dev = before 2025, judged = 2025 onwards. "
           "R = result in multiples of the initial risk; costs per round trip shown as % of price.\n"]
    verdict = {}
    for tf in ("15m", "1h"):
        df = load(tf)
        rep.append(f"\n## {tf}: {len(df):,} candles, {df.ts.iloc[0]:%Y-%m-%d} → {df.ts.iloc[-1]:%Y-%m-%d}\n")
        for label, kw in (("chart settings (chop + ADX20)", {}), ("chop only", {"use_adx": False}),
                          ("no filters (every Renko flip)", {"use_chop": False, "use_adx": False})):
            S = signals(df, **kw)
            t = simulate(S)
            t["ts"] = df.ts.iloc[t["i"]].reset_index(drop=True) if len(t) else []
            rows = []
            for per, sub in (("DEV", t[t.ts < CUT]), ("JUDGED", t[t.ts >= CUT])):
                for cost in COSTS:
                    for sch in SCHEMES:
                        rows.append({"period": per, "cost%": cost, "exit": sch, **stats(sub, sch, cost)})
            rep.append(f"\n### {label} — median stop {t.risk_pct.median():.2f}% of price, median hold {t.bars.median():.0f} bars\n"
                       + md(rows, ["period", "cost%", "exit", "trades", "win_rate", "avg_R", "total_R", "PF"]))
            if label.startswith("chart") :
                # random baseline on the judged period, best exit by judged avg R at 0.03%
                J = t[t.ts >= CUT]
                best = max(SCHEMES, key=lambda s: stats(J, s, 0.03).get("avg_R", -9))
                rng = np.random.default_rng(7)
                idx = np.where((df.ts >= CUT).to_numpy())[0][100:-500]
                base = []
                for _ in range(200):
                    pick = np.sort(rng.choice(idx, size=len(J), replace=False))
                    ent = [(int(i), int(d)) for i, d in zip(pick, rng.permutation(J["dir"].to_numpy()))]
                    rt = simulate(S, ent)
                    if len(rt): base.append(stats(rt, best, 0.03)["avg_R"])
                s = stats(J, best, 0.03)
                p95 = float(np.percentile(base, 95)); beats = s["avg_R"] > p95
                ok = s["avg_R"] > 0 and (s["PF"] or 0) >= 1.2 and beats
                verdict[tf] = {"best_exit": best, **s, "random_mean": round(float(np.mean(base)), 3),
                               "random_95": round(p95, 3), "beats_random": bool(beats), "PASS": bool(ok)}
                yr = []
                for y, g in t.groupby(pd.to_datetime(t.ts).dt.year):
                    yr.append({"year": y, **stats(g, best, 0.03)})
                rep.append(f"\n**By year ({best}, 0.03% cost):**\n" + md(yr, ["year", "trades", "win_rate", "avg_R", "total_R", "PF"]))
    rep.append("\n## Verdict (chart settings, judged period 2025+, 0.03% cost, best exit picked on judged data = generous)\n"
               + md([{"tf": k, **v} for k, v in verdict.items()],
                    ["tf", "best_exit", "trades", "win_rate", "avg_R", "PF", "random_mean", "random_95", "beats_random", "PASS"]))
    open(f"{OUT}/report.md", "w").write("\n".join(rep))
    json.dump(verdict, open(f"{OUT}/summary.json", "w"), indent=2)
    print("\n".join(rep))


if __name__ == "__main__":
    main()
