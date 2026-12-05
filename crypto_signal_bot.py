#!/usr/bin/env python3
"""
crypto_signal_bot.py — Hermes v12 daily dip-in-trend, PAPER trading on Hyperliquid data.

Runs every hour (GitHub Actions):
  * hourly:  replays the last closed 1h candles to fill paper limit orders and
             trigger stops (stop checked before anything else in a candle).
  * daily:   after each daily close (00:00 UTC): exit checks (bounce / time stop),
             scan of the most liquid perps, new limit orders, daily summary,
             safety switch.
Rules live in strategy_daily.py (shared with backtest_daily.py).
No account or API key is needed for paper mode.
"""
import json
import os
import time
import traceback
from datetime import datetime, timezone

import requests

import hl_data as H
import majors_live as MJL
import heads_up as HU
import strategy_daily as S
from strategy_daily import D

DAY_MS, HOUR_MS = S.DAY_MS, H.HOUR_MS
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(HERE, "signals_log.json")
STATE_FILE = os.path.join(HERE, "bot_state.json")
REQ_DIR = os.path.join(HERE, "close_requests")   # manual close requests from the web tracker
TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.getenv("TELEGRAM_CHAT_ID", "") or "5515185305"  # same fallback chat as v10
SCAN_TOP_BY_24H_VOLUME = 60     # pre-filter before ranking by 30-day volume
HALT_DD_PCT = 25.0              # safety switch: stop new entries beyond this drawdown
VENUE = "Hyperliquid (paper)"


def now_ms():
    return int(time.time() * 1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save(path, obj):
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(path + ".tmp", path)


def tg(msg):
    if not TG_TOKEN or not TG_CHAT:
        print(f"[TG-OFF] {msg}")
        return
    for _ in range(3):
        try:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              json={"chat_id": TG_CHAT, "text": msg, "parse_mode": "HTML"}, timeout=15)
            if r.status_code == 200:
                return
            print(f"Telegram {r.status_code}: {r.text[:200]}")
        except Exception as e:
            print(f"Telegram error: {e}")
        time.sleep(2)


def fmt(p):
    return f"{p:.6g}"


def tp_rule(side, level):
    if level is None:
        return "daily close beyond the 5-day extreme (checked after each 00:00 UTC close)"
    return (f"daily close above <code>{fmt(level)}</code>" if side == "LONG"
            else f"daily close below <code>{fmt(level)}</code>") + " (updated daily)"


def time_exit_iso(fill_t):
    return iso((fill_t // DAY_MS) * DAY_MS + (D.TIME_STOP_DAYS + 1) * DAY_MS)[:16].replace("T", " ") + " UTC"


def new_state():
    t = now_ms()
    return {"strategy": S.VERSION, "equity_cash": D.START_EQUITY, "slots": D.SLOTS_START,
            "peak_equity": D.START_EQUITY, "halted": False,
            "last_hour_t": (t // HOUR_MS) * HOUR_MS, "last_daily_t": (t // DAY_MS) * DAY_MS - DAY_MS,
            "orders": [], "positions": {}}


# ───────────────────────── trade bookkeeping ─────────────────────────
def open_position(st, log, o, fill, t):
    pos = {**o, "entry": fill, "fill_t": int(t)}
    pos["id"] = f"{datetime.fromtimestamp(t / 1000, tz=timezone.utc):%Y%m%d-%H}-{o['coin']}-{o['side'][0]}"
    st["positions"][o["coin"]] = pos
    log.append({"id": pos["id"], "strategy": S.VERSION, "time": iso(t), "pair": f"{o['coin']}/USD",
                "exchange": VENUE, "direction": o["side"], "style": "DAILY_DIP_IN_TREND",
                "entry": fill, "sl": o["stop"], "tp1": None, "tp_main": None,
                "notional": round(o["notional"], 2), "risk_pct": round(o["stop_pct"], 2),
                "capital": round(o["notional"], 2), "status": "OPEN", "result": None,
                "exit_price": None, "pnl_usd": None, "closed_at": None, "exit_time": None})
    qty = o["notional"] / fill
    risk = o["notional"] * abs(fill - o["stop"]) / fill
    stop_dist = (o["stop"] - fill) / fill * 100
    tg(f"⚡ <b>{o['side']} FILLED</b> (paper · daily dip-in-trend)\n"
       f"Pair: <code>{o['coin']}</code> perp (Hyperliquid)\n"
       f"Entry: <code>{fmt(fill)}</code>\n"
       f"SL: <code>{fmt(o['stop'])}</code> ({stop_dist:+.1f}%)\n"
       f"TP: {tp_rule(o['side'], o.get('tp_level'))}\n"
       f"Time exit: {time_exit_iso(t)} if neither SL nor TP hit\n"
       f"Size: ${o['notional']:,.2f} = {qty:.6g} {o['coin']} · Risk if SL hit: ${risk:,.2f} ({D.RISK_PCT:g}% of account)\n"
       + (f"Setup: RSI-3 {o['rsi']:.1f} | 20d {o['ret20'] * 100:+.1f}% | {'above' if o['side'] == 'LONG' else 'below'} SMA100 | ATR {o['atr_pct']:.1f}%\n" if 'rsi' in o else "")
       + f"Slots used: {len(st['positions'])} of {st['slots']}")


def close_position(st, log, coin, px, reason, t):
    pos = st["positions"].pop(coin)
    held = int((t // DAY_MS) * DAY_MS - (pos["fill_t"] // DAY_MS) * DAY_MS) // DAY_MS
    p = S.close_pnl(pos, px, held)
    st["equity_cash"] += p["net_usd"]
    won = p["net_usd"] > 0
    st["slots"] = S.next_slots(st["slots"], won)
    for rec in log:
        if rec.get("id") == pos["id"]:
            rec.update({"status": "WIN" if won else "LOSS", "result": "WIN" if won else "LOSS",
                        "exit_reason": reason, "exit_price": px, "closed_at": iso(t), "exit_time": iso(t),
                        "days_held": held, "pnl_usd": round(p["net_usd"], 2), "pnl_pct": round(p["net_pct"], 3),
                        "cost_usd": round(p["cost_usd"], 2), "r_multiple": round(p["r"], 2),
                        "equity_after": round(st["equity_cash"], 2)})
    tg(f"{'✅' if won else '❌'} <b>CLOSED {pos['side']}</b> <code>{coin}</code> (paper)\n"
       f"Reason: {reason} · {held} day(s)\nExit: <code>{fmt(px)}</code>\n"
       f"P&L after costs: <b>{p['net_usd']:+.2f} USD</b> ({p['net_pct']:+.2f}%)\n"
       f"Account: ${st['equity_cash']:,.2f} · Slots now {st['slots']}")


# ───────────────────────── hourly: fills & stops ─────────────────────────
def hourly(st, log, hour_end):
    coins = set(st["positions"]) | {o["coin"] for o in st["orders"]}
    for coin in sorted(coins):
        try:
            bars = H.closed_only(H.candles(coin, "1h", st["last_hour_t"], hour_end), HOUR_MS, hour_end)
        except Exception as e:
            print(f"[1h] {coin}: {e}")
            continue
        bars = bars[bars["t"] >= st["last_hour_t"]]
        for _, bar in bars.iterrows():
            t = int(bar["t"])
            if coin in st["positions"]:
                px = S.stop_hit(st["positions"][coin], bar)
                if px is not None:
                    close_position(st, log, coin, px, "STOP", t + HOUR_MS)
                continue
            for o in [o for o in st["orders"] if o["coin"] == coin]:
                if not (o["valid_from"] <= t < o["expire_t"]):
                    continue
                fill = S.try_fill(o, bar)
                if fill is None:
                    continue
                st["orders"].remove(o)
                open_position(st, log, o, fill, t)
                px = S.stop_hit(st["positions"][coin], bar, fill_bar=True)
                if px is not None:
                    close_position(st, log, coin, px, "STOP", t + HOUR_MS)
                break
    st["last_hour_t"] = hour_end


# ───────────────────────── daily: exits, scan, orders ─────────────────────────
def daily(st, log, day_t, uni):
    expired = [o for o in st["orders"] if o["expire_t"] <= day_t]
    st["orders"] = [o for o in st["orders"] if o["expire_t"] > day_t]
    marks = dict(zip(uni["coin"], uni["mark"]))
    live = uni[~uni["delisted"]].sort_values("day_ntl_vlm", ascending=False)
    coins = list(dict.fromkeys(list(live["coin"].head(SCAN_TOP_BY_24H_VOLUME)) + list(st["positions"])))
    feats = {}
    for coin in coins:
        try:
            d = H.closed_only(H.candles(coin, "1d", day_t - 400 * DAY_MS, day_t), DAY_MS, day_t)
            if len(d) >= 30:
                feats[coin] = S.features(d)
        except Exception as e:
            print(f"[1d] {coin}: {e}")
        time.sleep(0.2)

    # exits (bounce / time stop) at the current price ~ next open
    for coin in list(st["positions"]):
        f = feats.get(coin)
        if f is None or f.empty or int(f["t"].iloc[-1]) != day_t - DAY_MS:
            continue
        pos = st["positions"][coin]
        held = int((f["t"].iloc[-1] - (pos["fill_t"] // DAY_MS) * DAY_MS) // DAY_MS)
        reason = S.exit_signal(pos, f.iloc[-1], held)
        if reason:
            close_position(st, log, coin, float(marks.get(coin) or f["close"].iloc[-1]), reason, day_t)

    # mark-to-market equity + safety switch
    unreal = 0.0
    for coin, pos in st["positions"].items():
        m = marks.get(coin) or pos["entry"]
        unreal += pos["notional"] * ((m - pos["entry"]) / pos["entry"] if pos["side"] == "LONG" else (pos["entry"] - m) / pos["entry"])
    equity = st["equity_cash"] + unreal
    st["peak_equity"] = max(st.get("peak_equity", equity), equity)
    dd = (equity / st["peak_equity"] - 1) * 100
    if dd <= -HALT_DD_PCT and not st["halted"]:
        st["halted"] = True
        tg(f"🛑 <b>Safety switch</b>: drawdown {dd:.1f}% (limit {HALT_DD_PCT}%). "
           f"No new entries until you reset it. Open trades are still managed.")

    # new limit orders for the coming day
    rows = []
    for coin, f in feats.items():
        if f.empty or int(f["t"].iloc[-1]) != day_t - DAY_MS:
            continue
        r = f.iloc[-1].copy()
        r["coin"] = coin
        rows.append(r)
    placed = []
    if rows and not st["halted"]:
        import pandas as pd
        day = pd.DataFrame(rows)
        uni_set = S.rank_universe(day)
        cand = day[day["coin"].isin(uni_set) & ~day["coin"].isin(list(st["positions"])) &
                   (day["long_setup"] | day["short_setup"])].sort_values("dv30", ascending=False)
        capacity = st["slots"] - len(st["positions"])
        used = sum(p["notional"] for p in st["positions"].values())
        for _, r in cand.iterrows():
            if capacity <= 0:
                break
            o = S.make_order(r["coin"], "LONG" if r["long_setup"] else "SHORT", r)
            if o is None:
                continue
            n = S.size_notional(equity, o["stop_pct"], used)
            if n < 10:
                break
            f = feats[r["coin"]]
            last5 = f["close"].tail(D.EXIT_LOOKBACK)
            o.update({"notional": n, "signal_t": int(r["t"]), "valid_from": day_t, "expire_t": day_t + DAY_MS,
                      "tp_level": float(last5.max() if o["side"] == "LONG" else last5.min()),
                      "rsi": float(r["rsi"]), "ret20": float(r["ret20"]), "atr_pct": float(r["atr"] / r["close"] * 100),
                      "signal_close": float(r["close"])})
            tg(f"📝 <b>{o['side']} LIMIT ORDER</b> (paper · daily dip-in-trend)\n"
               f"Pair: <code>{o['coin']}</code> perp (Hyperliquid)\n"
               f"Limit entry: <code>{fmt(o['limit'])}</code> (last close {fmt(o['signal_close'])})\n"
               f"SL: <code>{fmt(o['stop'])}</code> ({(o['stop'] - o['limit']) / o['limit'] * 100:+.1f}% from entry)\n"
               f"TP: {tp_rule(o['side'], o['tp_level'])}\n"
               f"Time exit: {D.TIME_STOP_DAYS} days after fill\n"
               f"Size: ${n:,.2f} = {n / o['limit']:.6g} {o['coin']} · Risk if SL hit: ${n * o['stop_pct'] / 100:,.2f}\n"
               f"Setup: RSI-3 {o['rsi']:.1f} | 20d {o['ret20'] * 100:+.1f}% | {'above' if o['side'] == 'LONG' else 'below'} SMA100 | ATR {o['atr_pct']:.1f}%\n"
               f"Valid until {iso(day_t + DAY_MS)[:16].replace('T', ' ')} UTC; cancelled if not filled")
            st["orders"].append(o)
            placed.append(o)
            used += n
            capacity -= 1

    lines = [f"📊 <b>Daily summary</b> ({iso(day_t)[:10]}, paper · {S.VERSION})",
             f"Account: <b>${equity:,.2f}</b> (cash ${st['equity_cash']:,.2f}) · drawdown {dd:.1f}%",
             f"Slots: {len(st['positions'])}/{st['slots']}" + (" · 🛑 HALTED" if st["halted"] else "")]
    for coin, p in st["positions"].items():
        m = marks.get(coin) or p["entry"]
        ch = ((m - p["entry"]) / p["entry"] if p["side"] == "LONG" else (p["entry"] - m) / p["entry"]) * 100
        f = feats.get(coin)
        if f is not None and not f.empty:
            last5 = f["close"].tail(D.EXIT_LOOKBACK)
            p["tp_level"] = float(last5.max() if p["side"] == "LONG" else last5.min())
        days = int((day_t - (p["fill_t"] // DAY_MS) * DAY_MS) // DAY_MS) - 1
        lines.append(f"• {p['side']} {coin}: {ch:+.1f}% (${p['notional'] * ch / 100:+.2f}) · entry {fmt(p['entry'])} · SL {fmt(p['stop'])}"
                     f" · TP close {'>' if p['side'] == 'LONG' else '<'} {fmt(p['tp_level']) if p.get('tp_level') else 'n/a'}"
                     f" · day {max(days, 0)}/{D.TIME_STOP_DAYS}")
    lines.append(f"New limit orders: {len(placed)}" + (" — " + ", ".join(f"{o['side'][0]} {o['coin']} @ {fmt(o['limit'])}" for o in placed) if placed else ""))
    if expired:
        lines.append(f"Expired unfilled: {', '.join(o['coin'] for o in expired)}")
    top = live.head(5)
    lines.append("Top 24h volume: " + ", ".join(f"{c} ${v / 1e6:,.0f}M" for c, v in zip(top["coin"], top["day_ntl_vlm"])))
    tg("\n".join(lines))
    st["last_daily_t"] = day_t


def process_close_requests(st, log):
    """Manual closes requested from the tracker: one JSON file per request in close_requests/.
    Closes the paper position at the current mark (taker fee + slippage), or cancels a pending order.
    Exit reason MANUAL keeps these separate from the strategy's own exits."""
    if not os.path.isdir(REQ_DIR):
        return
    files = sorted(f for f in os.listdir(REQ_DIR) if f.endswith(".json"))
    if not files:
        return
    marks = {}
    try:
        u = H.universe()
        marks = dict(zip(u["coin"], u["mark"]))
    except Exception as e:
        print(f"[close] universe unavailable, retry next run: {e}")
        return
    for fn in files:
        fp = os.path.join(REQ_DIR, fn)
        req = load(fp, {})
        coin = str(req.get("coin", "")).strip()
        who = req.get("source", "tracker")
        strat = req.get("strategy")
        majors_open = coin in st.get("majors", {}).get("positions", {})
        # the paper exit is locked at the price/time of the click (if recent); otherwise the current mark
        click_px, click_t = req.get("price"), req.get("requested_ms")
        fresh = bool(click_px) and isinstance(click_t, (int, float)) and 0 <= now_ms() - click_t <= 3 * 3_600_000
        if fresh:
            marks = {**marks, coin: float(click_px)}
        when = int(click_t) if fresh else now_ms()
        if majors_open and (strat == MJL.VERSION or coin not in st["positions"]):
            px = marks.get(coin)
            if not px:
                print(f"[close] no price for {coin}, retry next run")
                continue
            MJL.close(st, log, coin, float(px), when, tg)
        elif coin in st["positions"]:
            px = marks.get(coin)
            if not px:
                print(f"[close] no price for {coin}, retry next run")
                continue
            close_position(st, log, coin, float(px), "MANUAL", when)
        elif any(o["coin"] == coin for o in st["orders"]):
            st["orders"] = [o for o in st["orders"] if o["coin"] != coin]
            tg(f"🗑️ <b>Order cancelled</b> <code>{coin}</code> (paper, manual from {who})")
        else:
            tg(f"ℹ️ Close request for <code>{coin or '?'}</code> ignored: no open trade or order (from {who})")
        os.remove(fp)


def main():
    st = load(STATE_FILE, {})
    if st.get("strategy") != S.VERSION:
        st = new_state()
        tg(f"🤖 <b>Hermes {S.VERSION} started</b> (paper only, Hyperliquid data)\n"
           f"Start balance ${D.START_EQUITY:,.0f} · {D.SLOTS_START} slots · {D.RISK_PCT}% risk per trade\n"
           f"Daily summary after each 00:00 UTC close; alerts on fills and exits.")
    st["slots"] = min(max(st.get("slots", D.SLOTS_START), D.SLOTS_MIN), D.SLOTS_MAX)  # apply slot-rule changes
    log = load(LOG_FILE, [])
    t = now_ms()
    hour_end = (t // HOUR_MS) * HOUR_MS
    day_t = (t // DAY_MS) * DAY_MS
    uni = None
    try:
        process_close_requests(st, log)          # first: a click is honoured at its own price
        if hour_end > st["last_hour_t"]:
            hourly(st, log, hour_end)
        if hour_end > MJL.state(st, t)["last_hour_t"]:
            MJL.hourly(st, log, hour_end, tg)
        if day_t > st["last_daily_t"]:
            uni = H.universe()
            daily(st, log, day_t, uni)
        if day_t > MJL.state(st, t)["last_daily_t"]:
            uni = uni if uni is not None else H.universe()
            MJL.daily(st, log, day_t, dict(zip(uni["coin"], uni["mark"])), tg)
    except Exception:
        traceback.print_exc()
        tg("⚠️ Hermes v12 run error — check the Actions log")
    # information-only alerts; isolated so a failure here can never affect trading
    try:
        if HU.due(st, t):
            HU.run(st, t, uni if uni is not None else H.universe(), tg)
    except Exception:
        traceback.print_exc()
    save(LOG_FILE, log)
    save(STATE_FILE, st)
    print(f"[RUN] equity_cash={st['equity_cash']:.2f} positions={len(st['positions'])} orders={len(st['orders'])} slots={st['slots']}")


if __name__ == "__main__":
    main()
