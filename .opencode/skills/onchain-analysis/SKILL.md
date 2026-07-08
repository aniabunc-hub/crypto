---
name: onchain-analysis
description: Use when you need to check on-chain metrics — large exchange inflows signal potential sell-offs, outflows signal accumulation. Uses public APIs for top coins.
---

# On-Chain / Exchange Flow Skill

Track large movements of coins to/from exchanges. Significant exchange inflows often precede sell-offs, while outflows suggest accumulation.

## Exchange Flow via Public APIs

### 1. Whale Alert / CryptoQuant (free tier)

```python
import urllib.request, json

# Check for large transactions (simplified — check recent txs for top coins)
# Alternatively use mempool.space for BTC, Etherscan for ETH
```

### 2. Glassnode Lite Metrics (via CoinDesk / CoinMetrics free APIs)

```python
# CoinMetrics community data
url = "https://community-api.coinmetrics.io/v2/asset/metrics"
# Limited free access
```

### 3. Alternative: Web Search for Recent Flows

```python
# Use webfetch to check current news about exchange flows
# "BTC exchange inflow" → check if there are reports of large movements
```

## Exchange Balance Estimation (Simplified)

Track recent large trades on spot order book as proxy:

```python
ex = ccxt.binance({"enableRateLimit": True})
ob = ex.fetch_order_book(symbol, 100)
bids = sum(b[0] * b[1] for b in ob["bids"])  # notional on bid side
asks = sum(a[0] * a[1] for a in ob["asks"])  # notional on ask side
depth_ratio = bids / asks if asks else 1
# depth_ratio < 0.5 = heavy sell wall (potential distribution)
# depth_ratio > 2.0 = heavy buy wall (potential accumulation)
```

## Exchange Inflow/Outflow Proxy (via Price-Volume)

```python
from core.data_fetcher import DataFetcher

fd = DataFetcher(symbol, "1h", limit=48)
df = fd.fetch_ohlcv()
volumes = df["volume"].values
prices = df["close"].values

# Volume spike with price drop = possible distribution
# Volume spike with price rise = possible accumulation
vol_avg = volumes.mean()
vol_last = volumes[-1]
vol_ratio = vol_last / vol_avg

price_change = (prices[-1] / prices[0] - 1) * 100
```

## On-Chain Metrics to Track

| Metric | Bullish | Bearish | Source |
|--------|---------|---------|--------|
| Exchange Net Flow | Negative (outflow) | Positive (inflow) | CryptoQuant / Glassnode |
| Whale Tx Count (>$1M) | Decreasing | Increasing | Whale Alert |
| Exchange Reserve | Falling | Rising | CoinMetrics |
| Supply on Exchanges | Decreasing | Increasing | Glassnode |

## Simplified Signal Logic

```python
def onchain_signal(symbol):
    data = {
        "exchange_inflow": None,   # bull/bear/neutral
        "whale_activity": None,    # calm/elevated/extreme
        "volume_anomaly": None,     # normal/suspicious/extreme
    }

    # Use volume anomaly as proxy when direct on-chain is unavailable
    fd = DataFetcher(symbol, "1h", limit=48)
    df = fd.fetch_ohlcv()
    vols = df["volume"].values
    recent_avg = float(vols[-6:].mean())  # last 6 hours
    overall_avg = float(vols.mean())
    vol_spike = recent_avg / overall_avg if overall_avg > 0 else 1

    if vol_spike > 3.0:
        data["volume_anomaly"] = "extreme — possible large exchange movement"
    elif vol_spike > 2.0:
        data["volume_anomaly"] = "elevated — unusual activity"

    # Price-volume divergence
    closes = df["close"].values.astype(float)
    price_dir = 1 if closes[-1] > closes[-6] else -1
    vol_dir = 1 if vols[-6:].mean() > vols[-12:-6].mean() else -1

    if price_dir == 1 and vol_dir == -1:
        data["verdict"] = "weak_up — price rising on falling volume (fakeout risk)"
    elif price_dir == -1 and vol_dir == 1:
        data["verdict"] = "distribution — price falling on rising volume (real selling)"
    elif price_dir == 1 and vol_dir == 1:
        data["verdict"] = "accumulation — price rising with volume (strong)"
    else:
        data["verdict"] = "neutral — low activity"

    return data
```
