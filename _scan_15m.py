import ccxt, json, numpy as np

ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "spot"}})

# top 10 by absolute 24h move (all dumpers) + notable gainers for balanced directional view
syms = ["PHB/USDT","ATA/USDT","A2Z/USDT","HMSTR/USDT","DENT/USDT",
        "FIO/USDT","SCRT/USDT","EPIC/USDT","OPG/USDT","TLM/USDT",
        "SPELL/USDT","UTK/USDT","LDO/USDT","KMNO/USDT","AGLD/USDT","APE/USDT"]

def analyze(sym):
    try:
        ohlcv = ex.fetch_ohlcv(sym, "15m", limit=96)
    except Exception as e:
        return {"symbol": sym, "error": str(e)}
    df = np.array(ohlcv, dtype=float)
    ts, o, h, l, c, v = df[:,0], df[:,1], df[:,2], df[:,3], df[:,4], df[:,5]
    last = float(c[-1])
    hh = float(np.max(h)); ll = float(np.min(l))
    n = 48
    x = np.arange(n); y = c[-n:]
    slope = np.polyfit(x, y, 1)[0]
    slope_pct = slope / y[0] * 100
    recent = c[-8:]
    avg_vol = float(np.mean(v[-21:-1]))
    last_vol = float(v[-1])
    vol_ratio = last_vol / avg_vol if avg_vol > 0 else 0
    pos = (last - ll) / (hh - ll) if hh > ll else 0.5
    near_high = bool(last >= hh * 0.99)
    near_low = bool(last <= ll * 1.01)
    last4 = c[-4:]
    direction = "UP" if last4[-1] > last4[0] else "DOWN"
    # RSI-ish: count up vs down closes over last 14
    chg = np.diff(c[-15:])
    ups = np.sum(chg > 0); downs = np.sum(chg < 0)
    return {
        "symbol": sym,
        "last": last,
        "trend_slope_pct_per_15m": round(slope_pct, 4),
        "pos_in_24h_range_pct": round(pos*100, 1),
        "near_24h_high": near_high,
        "near_24h_low": near_low,
        "last_candle_vol_ratio_vs_20avg": round(vol_ratio, 2),
        "last4_direction": direction,
        "last4_change_pct": round((last4[-1]/last4[0]-1)*100, 2),
        "up_candles_last15": int(ups),
        "down_candles_last15": int(downs),
        "high_24h": hh, "low_24h": ll,
    }

res = []
for sym in syms:
    res.append(analyze(sym))
print(json.dumps(res, indent=1))
