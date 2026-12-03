"""
majors_live.py — PAPER trading of the majors module (BTC/ETH/SOL/BNB daily trend-following).

Rules: majors.py (same code as the backtest). Live differences, set by the user on 2026-12-03:
  * fixed $300 notional per trade (no risk-based sizing, no total money cap); one trade per coin.
Flow (called from crypto_signal_bot.py on every run):
  * hourly(): checks each open position's stop against the closed 1h candles (stop order fills at the
    stop, or at the candle open if it gapped through).
  * daily(): after each 00:00 UTC close: trail stops (3 ATR behind the best close), then new entries
    on 20-day closing breakouts in the SMA100 direction, filled at the current price.
  * close(): manual close from the tracker (exit reason MANUAL).
State lives in bot_state.json["majors"]; trades go to signals_log.json with strategy "majors-trend".
"""
from datetime import datetime, timezone

import hl_data as H
import majors as MJ
from majors import M

VERSION = "majors-trend"
NOTIONAL = 300.0
DAY_MS, HOUR_MS = 86_400_000, 3_600_000


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _fmt(p):
    return f"{p:.6g}"


def state(st, now_ms):
    m = st.setdefault("majors", {})
    m.setdefault("strategy", VERSION)
    m.setdefault("positions", {})
    m.setdefault("realized", 0.0)
    m.setdefault("last_hour_t", (now_ms // HOUR_MS) * HOUR_MS)
    m.setdefault("last_daily_t", (now_ms // DAY_MS) * DAY_MS)  # first scan after the next daily close
    return m


def _pnl(pos, px, days):
    n, e = pos["notional"], pos["entry"]
    gross = n * ((px - e) / e if pos["side"] == "LONG" else (e - px) / e)
    side_cost = (M.TAKER_FEE_PCT + M.SLIPPAGE_PCT) / 100
    cost = n * side_cost + n * px / e * side_cost + n * M.FUNDING_PCT_PER_DAY / 100 * max(days, 1)
    net = gross - cost
    return net, net / n * 100, net / pos["risk_usd"], cost


def _close(m, log, coin, px, reason, t, tg):
    p = m["positions"].pop(coin)
    days = int((t - p["fill_t"]) // DAY_MS)
    net, pct, r, cost = _pnl(p, px, days)
    m["realized"] += net
    won = net > 0
    for rec in log:
        if rec.get("id") == p["id"]:
            rec.update({"status": "WIN" if won else "LOSS", "result": "WIN" if won else "LOSS", "exit_reason": reason,
                        "exit_price": px, "closed_at": _iso(t), "exit_time": _iso(t), "days_held": days,
                        "pnl_usd": round(net, 2), "pnl_pct": round(pct, 3), "cost_usd": round(cost, 2),
                        "r_multiple": round(r, 2), "sl": p["stop"]})
    tg(f"{'✅' if won else '❌'} <b>MAJORS CLOSED {p['side']}</b> <code>{coin}</code> (paper)\n"
       f"Reason: {reason} · {days} day(s)\nEntry <code>{_fmt(p['entry'])}</code> → exit <code>{_fmt(px)}</code>\n"
       f"P&L after costs: <b>{net:+.2f} USD</b> ({pct:+.2f}%, {r:+.2f}R)\n"
       f"Majors realised total: ${m['realized']:+,.2f}")


def hourly(st, log, hour_end, tg):
    m = state(st, hour_end)
    for coin in list(m["positions"]):
        try:
            bars = H.closed_only(H.candles(coin, "1h", m["last_hour_t"], hour_end), HOUR_MS, hour_end)
        except Exception as e:
            print(f"[majors 1h] {coin}: {e}")
            continue
        p = m["positions"][coin]
        for _, b in bars[bars["t"] >= max(m["last_hour_t"], p["fill_t"])].iterrows():
            hit = b["low"] <= p["stop"] if p["side"] == "LONG" else b["high"] >= p["stop"]
            if hit:
                px = min(b["open"], p["stop"]) if p["side"] == "LONG" else max(b["open"], p["stop"])
                if b["t"] <= p["fill_t"]:         # the candle the entry happened in: fill at the stop
                    px = p["stop"]
                _close(m, log, coin, float(px), "STOP", int(b["t"]) + HOUR_MS, tg)
                break
    m["last_hour_t"] = hour_end


def daily(st, log, day_t, marks, tg):
    m = state(st, day_t)
    if day_t <= m["last_daily_t"]:
        return
    lines, new = [], []
    for coin in MJ.COINS:
        try:
            d = H.closed_only(H.candles(coin, "1d", day_t - 400 * DAY_MS, day_t), DAY_MS, day_t)
        except Exception as e:
            print(f"[majors 1d] {coin}: {e}")
            continue
        if len(d) < M.TREND_SMA + 5 or int(d["t"].iloc[-1]) != day_t - DAY_MS:
            continue
        f = MJ.features(d)
        row = f.iloc[-1]
        close, atr = float(row["close"]), float(row["atr"])
        p = m["positions"].get(coin)
        if p:  # trail the stop after the close (only ever tightens)
            if p["side"] == "LONG":
                p["best"] = max(p["best"], close)
                p["stop"] = max(p["stop"], p["best"] - M.TRAIL_ATR * atr)
                ch = (close / p["entry"] - 1) * 100
            else:
                p["best"] = min(p["best"], close)
                p["stop"] = min(p["stop"], p["best"] + M.TRAIL_ATR * atr)
                ch = (p["entry"] / close - 1) * 100
            for rec in log:
                if rec.get("id") == p["id"]:
                    rec["sl"] = p["stop"]
            lines.append(f"• {p['side']} {coin}: {ch:+.1f}% (${p['notional'] * ch / 100:+.2f}) · entry {_fmt(p['entry'])}"
                         f" · trail stop {_fmt(p['stop'])} · day {int((day_t - p['fill_t']) // DAY_MS)}")
            continue
        if not (row["long_sig"] or row["short_sig"]):
            trend = "up" if close > row["sma"] else "down"
            lines.append(f"• {coin}: no entry (trend {trend}; 20-day range {_fmt(row['lo'])}–{_fmt(row['hi'])}, close {_fmt(close)})")
            continue
        side = "LONG" if row["long_sig"] else "SHORT"
        px = float(marks.get(coin) or close)
        dist = M.INIT_STOP_ATR * atr
        stop = px - dist if side == "LONG" else px + dist
        pos = {"side": side, "entry": px, "stop": stop, "notional": NOTIONAL, "risk_usd": NOTIONAL * dist / px,
               "best": px, "fill_t": day_t, "id": f"{datetime.fromtimestamp(day_t / 1000, tz=timezone.utc):%Y%m%d}-{coin}-M{side[0]}"}
        m["positions"][coin] = pos
        log.append({"id": pos["id"], "strategy": VERSION, "time": _iso(day_t), "pair": f"{coin}/USD",
                    "exchange": "Hyperliquid (paper)", "direction": side, "style": "MAJORS_TREND", "entry": px, "sl": stop,
                    "tp1": None, "tp_main": None, "notional": NOTIONAL, "risk_pct": round(dist / px * 100, 2),
                    "capital": NOTIONAL, "status": "OPEN", "result": None, "exit_price": None, "pnl_usd": None,
                    "closed_at": None, "exit_time": None})
        new.append(coin)
        tg(f"🏛️ <b>MAJORS {side} OPENED</b> (paper · trend-following)\n"
           f"Pair: <code>{coin}</code> perp (Hyperliquid)\n"
           f"Entry: <code>{_fmt(px)}</code> (market, after the daily close)\n"
           f"SL: <code>{_fmt(stop)}</code> ({(stop - px) / px * 100:+.1f}%), then trails {M.TRAIL_ATR:g} ATR behind the best close\n"
           f"TP: none — the trailing stop exits; no time limit\n"
           f"Size: ${NOTIONAL:,.0f} = {NOTIONAL / px:.6g} {coin} · Loss if first SL hit: ${NOTIONAL * dist / px:,.2f}\n"
           f"Why: close {'above the 20-day high' if side == 'LONG' else 'below the 20-day low'} "
           f"({_fmt(row['hi'] if side == 'LONG' else row['lo'])}), trend {'above' if side == 'LONG' else 'below'} SMA100 ({_fmt(row['sma'])})")
    unreal = 0.0
    for coin, p in m["positions"].items():
        px = float(marks.get(coin) or p["entry"])
        unreal += p["notional"] * ((px - p["entry"]) / p["entry"] if p["side"] == "LONG" else (p["entry"] - px) / p["entry"])
    tg(f"🏛️ <b>Majors daily</b> ({_iso(day_t)[:10]}, paper · $300 per trade)\n"
       f"Open: {len(m['positions'])}/4 · open P&L ${unreal:+,.2f} · realised ${m['realized']:+,.2f}\n" + "\n".join(lines)
       + (f"\nNew today: {', '.join(new)}" if new else ""))
    m["last_daily_t"] = day_t


def close(st, log, coin, px, t, tg):
    m = state(st, t)
    if coin not in m["positions"]:
        return False
    _close(m, log, coin, float(px), "MANUAL", t, tg)
    return True
