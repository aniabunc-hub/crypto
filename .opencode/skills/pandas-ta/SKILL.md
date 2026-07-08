---
name: pandas-ta
description: Technical analysis indicators via pandas-ta library. 130+ indicators: RSI, MACD, Bollinger Bands, ATR, SuperTrend, Ichimoku. For data-driven signal generation alongside AI analysis.
---

# Pandas-TA: Technical Indicators for Crypto

Computes technical indicators using `pandas-ta` library. Used by `market-scanner` and `technical-analyst` to add quantitative context to AI reasoning.

## Setup

```bash
pip install pandas-ta
```

## Quick Run

```bash
python -c "
import sys; sys.path.insert(0, '.')
from core.data_fetcher import DataFetcher
import pandas_ta as ta
import json

fd = DataFetcher('SOL/USDT', '15m', limit=100)
df = fd.fetch_ohlcv()

# Core indicators
df.ta.rsi(length=14, append=True)
df.ta.macd(append=True)
df.ta.bbands(length=20, append=True)
df.ta.atr(length=14, append=True)
df.ta.ema(length=9, append=True)
df.ta.ema(length=21, append=True)

last = df.iloc[-1]
r = {
    'price': float(last['close']),
    'rsi_14': round(float(last.get('RSI_14', 0)), 1),
    'macd_val': round(float(last.get('MACD_12_26_9', 0)), 4),
        'bb_lower': round(float(last[[c for c in df.columns if str(c).startswith('BBL')][0]]), 4),
        'bb_upper': round(float(last[[c for c in df.columns if str(c).startswith('BBU')][0]]), 4),
    'atr_14': round(float(last.get('ATRr_14', 0)), 4),
    'ema_9': round(float(last.get('EMA_9', 0)), 4),
    'ema_21': round(float(last.get('EMA_21', 0)), 4),
}
print(json.dumps(r, indent=2))
"
```

## Key Indicators for 15m Trading

### RSI (Relative Strength Index) — 14 period
```python
rsi = df.ta.rsi(length=14)
last_rsi = rsi.iloc[-1]
# < 30 = oversold (potential LONG)
# 30-45 = weak/accumulation zone
# 45-55 = neutral
# 55-70 = strong
# > 70 = overbought (potential SHORT)
```

### MACD (Moving Average Convergence Divergence)
```python
df.ta.macd(fast=12, slow=26, signal=9)
# MACD > Signal = bullish momentum
# MACD < Signal = bearish momentum
# MACD histogram expanding = trend accelerating
```

### Bollinger Bands (20, 2σ)
```python
df.ta.bbands(length=20)
# Price near lower band + recovering = LONG entry
# Price near upper band + reversing = SHORT entry
# Band squeeze (narrowing) = breakout imminent
```

### ATR (Average True Range) — 14 period
```python
atr = df.ta.atr(length=14)
# ATR = expected price range per candle
# SL placement: entry ± 1.5×ATR
# High ATR = volatile, reduce size
```

### EMA Cross (9/21)
```python
df.ta.ema(length=9, append=True)
df.ta.ema(length=21, append=True)
# EMA9 > EMA21 = short-term uptrend
# EMA9 crosses above EMA21 = bullish signal
# EMA9 crosses below EMA21 = bearish signal
```

### Volume Indicators
```python
df.ta.obv(append=True)  # On-Balance Volume
# OBV rising = accumulation
# OBV falling = distribution
# OBV divergence from price = reversal signal
```

## Signal Generation from Indicators

```python
def indicator_signal(df):
    """Convert indicator readings to signal score (-1 to +1)."""
    last = df.iloc[-1]
    score = 0.0

    rsi = float(last.get('RSI_14', 50))
    if rsi < 30: score += 0.3
    elif rsi < 40: score += 0.15
    elif rsi > 70: score -= 0.3
    elif rsi > 60: score -= 0.15

    ema9 = float(last.get('EMA_9', 0))
    ema21 = float(last.get('EMA_21', 0))
    if ema9 > ema21: score += 0.2

    bbl = [c for c in df.columns if str(c).startswith('BBL')]
    bbu = [c for c in df.columns if str(c).startswith('BBU')]
    bb_low = float(last[bbl[0]]) if bbl else 0.0
    bb_high = float(bbu[0]) if bbu else 0.0
    price = float(last['close'])
    if price < bb_low * 1.01: score += 0.2  # near/at lower band
    if price > bb_high * 0.99: score -= 0.2  # near/at upper band

    macd = float(last.get('MACD_12_26_9', 0))
    macd_s = float(last.get('MACDs_12_26_9', 0))
    if macd > macd_s: score += 0.15
    else: score -= 0.15

    return max(-1, min(1, score))
```

## Integration with AI Agents

- `market-scanner`: run indicators, return values + raw OHLCV
- `technical-analyst`: use indicator readings as data points for AI reasoning
- `signal-aggregator`: indicator_signal() as one of many inputs

## Common Patterns to Alert On

| Pattern | Indicator Reading | Signal |
|---|---|---|
| RSI oversold + BB lower band | RSI < 30 AND price near BBL | STRONG LONG |
| RSI overbought + BB upper band | RSI > 70 AND price near BBU | STRONG SHORT |
| MACD divergence | MACD rising but price falling | Reversal LONG |
| Volume spike + RSI mid | Volume > 2× avg AND RSI 40-60 | Breakout incoming |