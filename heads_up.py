"""
heads_up.py — "setup forming" alerts. INFORMATION ONLY: never opens, changes or closes a trade.

Every 4 hours (04, 08, 12, 16, 20 UTC; 00 UTC is skipped because the real daily scan runs then)
it looks at the still-forming daily candle and tells you which coins would trigger, or are close
to triggering, at the next 00:00 UTC close. Trades are still only placed by the tested rules at
the daily close. The only state it keeps is st["heads_up"] (which alerts were already sent today).
"""
import hl_data as H
import majors as MJ
import strategy_daily as S

HOUR_MS, DAY_MS = 3_600_000, 86_400_000
SLOT_MS = 4 * HOUR_MS
NEAR_PCT = 2.0          # majors: "close to the 20-day breakout" if within 2%
V12_SCAN = 40           # v12: coins checked (top by 24h volume)
MAX_ITEMS = 8


def _fmt(p):
    return f"{p:.6g}"


def due(st, now_ms):
    hu = st.get("heads_up") or {}
    slot = now_ms // SLOT_MS
    return slot > hu.get("slot", -1) and (slot * SLOT_MS // HOUR_MS) % 24 != 0


def run(st, now_ms, uni, tg):
    hu = st.setdefault("heads_up", {})
    slot = now_ms // SLOT_MS
    if not due(st, now_ms):
        return
    hu["slot"] = slot
    day = now_ms // DAY_MS
    if hu.get("day") != day:
        hu["day"], hu["sent"] = day, []
    sent = set(hu.get("sent", []))
    hours_left = ((day + 1) * DAY_MS - now_ms) / HOUR_MS
    items = []

    # majors: provisional 20-day breakout on the forming daily candle
    held = (st.get("majors") or {}).get("positions", {})
    for coin in MJ.COINS:
        if coin in held:
            continue
        try:
            d = H.candles(coin, "1d", now_ms - 400 * DAY_MS, now_ms)
        except Exception as e:
            print(f"[heads-up] {coin}: {e}")
            continue
        if len(d) < MJ.M.TREND_SMA + 5:
            continue
        r = MJ.features(d).iloc[-1]
        c = float(r["close"])
        if r["long_sig"] or r["short_sig"]:
            side = "LONG" if r["long_sig"] else "SHORT"
            lvl = r["hi"] if side == "LONG" else r["lo"]
            txt = f"🏛️ {coin} {side}: would trigger if it closed now ({_fmt(c)} {'above' if side == 'LONG' else 'below'} {_fmt(lvl)})"
        elif c > r["sma"] and (r["hi"] - c) / c * 100 <= NEAR_PCT:
            side, txt = "LONG", f"🏛️ {coin} LONG: {(r['hi'] - c) / c * 100:.1f}% below its 20-day high {_fmt(r['hi'])} (uptrend)"
        elif c < r["sma"] and (c - r["lo"]) / c * 100 <= NEAR_PCT:
            side, txt = "SHORT", f"🏛️ {coin} SHORT: {(c - r['lo']) / c * 100:.1f}% above its 20-day low {_fmt(r['lo'])} (downtrend)"
        else:
            continue
        key = f"M:{coin}:{side}"
        if key not in sent:
            items.append(txt)
            sent.add(key)

    # v12: dip-in-trend setup on the forming daily candle (most liquid coins only)
    if uni is not None:
        live = uni[~uni["delisted"]].sort_values("day_ntl_vlm", ascending=False).head(V12_SCAN)
        for coin in live["coin"]:
            if coin in st.get("positions", {}) or any(o["coin"] == coin for o in st.get("orders", [])):
                continue
            try:
                d = H.candles(coin, "1d", now_ms - 300 * DAY_MS, now_ms)
            except Exception as e:
                print(f"[heads-up] {coin}: {e}")
                continue
            if len(d) < S.D.MIN_HISTORY:
                continue
            r = S.features(d).iloc[-1]
            if not (r["long_setup"] or r["short_setup"]):
                continue
            side = "LONG" if r["long_setup"] else "SHORT"
            key = f"V:{coin}:{side}"
            if key not in sent:
                items.append(f"📉 v12 {coin} {side}: dip-in-trend forming (RSI-3 {r['rsi']:.0f}, "
                             f"{'above' if side == 'LONG' else 'below'} SMA100)")
                sent.add(key)
            if len(items) >= MAX_ITEMS:
                break

    hu["sent"] = sorted(sent)
    if items:
        tg("🔔 <b>Setups forming</b> (info only — no trade placed)\n"
           + "\n".join(items[:MAX_ITEMS])
           + f"\n\nThe bot trades only if the setup still holds at the 00:00 UTC close "
             f"(about {hours_left:.0f} h from now, 02:00 Helsinki).")
