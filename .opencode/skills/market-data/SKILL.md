---
name: market-data
description: Use when you need to fetch real-time OHLCV data, current prices, or market data from Binance via ccxt. Essential for market-scanner agent.
---

# Market Data Skill

Fetch real cryptocurrency market data from Binance exchange.

## Getting OHLCV Data

```python
import sys; sys.path.insert(0, '.')
from core.data_fetcher import DataFetcher

# For a single symbol
fd = DataFetcher(symbol="SOL/USDT", timeframe="15m", limit=100)
df = fd.fetch_ohlcv()

# Key fields: timestamp, open, high, low, close, volume
current_price = df["close"].iloc[-1]
current_volume = df["volume"].iloc[-1]
```

## Supported Symbol Format

- `BTC/USDT`, `ETH/USDT`, `SOL/USDT`, `BNB/USDT`, `XRP/USDT`
- Any USDT pair available on Binance spot market

## Timeframes

- `1m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d`, `1w`

## Fallback

If Binance API is unavailable, `DataFetcher` automatically generates simulated OHLCV data.
The simulation uses random walk from base price $80.34.
