import ccxt, json

ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "spot"}})
tickers = ex.fetch_tickers()
usdt = {k: v for k, v in tickers.items() if k.endswith('/USDT') and (v.get('quoteVolume') or 0) > 0}
liquid = {k: v for k, v in usdt.items() if (v.get('quoteVolume') or 0) > 1_000_000}
movers = sorted(liquid.items(), key=lambda x: abs(x[1].get('percentage') or 0), reverse=True)
top = movers[:40]
out = []
for sym, t in top:
    out.append({
        "symbol": sym,
        "last": t.get('last'),
        "percentage_24h": t.get('percentage'),
        "quoteVolume_24h": t.get('quoteVolume'),
        "high_24h": t.get('high'),
        "low_24h": t.get('low'),
    })
print(json.dumps(out, indent=1))
