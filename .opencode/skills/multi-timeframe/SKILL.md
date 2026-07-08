---
name: multi-timeframe
description: Use when you need to confirm that a short-term signal (e.g. 15m) aligns with the higher timeframe trend (e.g. 4h). Eliminates false signals from noise.
---

# Multi-Timeframe Confirmation Skill

A 15m signal alone is noisy. Confirming it aligns with the 4h/1d trend drastically reduces false entries. This skill checks trend alignment across timeframes.

## Core Logic

```python
from core.data_fetcher import DataFetcher

def get_trend(symbol, timeframe, limit=50):
    fd = DataFetcher(symbol, timeframe, limit=limit)
    df = fd.fetch_ohlcv()
    closes = df["close"].values.astype(float)
    ema9 = sum(closes[-9:]) / 9
    ema21 = sum(closes[-21:]) / 21
    price = closes[-1]

    # Trend direction
    if ema9 > ema21 and price > ema9:
        return "uptrend", 1
    elif ema9 < ema21 and price < ema9:
        return "downtrend", -1
    elif price > ema9:
        return "weak_uptrend", 0.5
    elif price < ema9:
        return "weak_downtrend", -0.5
    else:
        return "neutral", 0
```

## Multi-Timeframe Check

```python
def multi_tf_confirmation(symbol):
    timeframes = [
        ("5m", 1.0),    # quick noise filter
        ("15m", 2.0),   # entry timeframe
        ("1h", 4.0),    # medium trend
        ("4h", 16.0),   # main trend
    ]

    results = {}
    for tf, _ in timeframes:
        trend, score = get_trend(symbol, tf)
        results[tf] = {"trend": trend, "score": score}

    # Check alignment
    signal_15m = results["15m"]["score"]
    trend_4h = results["4h"]["score"]

    if signal_15m == 0:
        return {"signal": "NEUTRAL", "confidence": 0, "reasoning": "No clear 15m signal"}

    if signal_15m > 0 and trend_4h > 0:
        return {"signal": "LONG", "confidence": 0.8, "reasoning": "15m LONG aligns with 4h uptrend"}
    elif signal_15m < 0 and trend_4h < 0:
        return {"signal": "SHORT", "confidence": 0.8, "reasoning": "15m SHORT aligns with 4h downtrend"}
    elif signal_15m > 0 and trend_4h < 0:
        return {"signal": "NEUTRAL", "confidence": 0.3, "reasoning": "15m LONG contra 4h downtrend — counter-trend bounce, high risk"}
    elif signal_15m < 0 and trend_4h > 0:
        return {"signal": "NEUTRAL", "confidence": 0.3, "reasoning": "15m SHORT contra 4h uptrend — dip buy opportunity or fakeout"}
    else:
        return {"signal": "NEUTRAL", "confidence": 0.2, "reasoning": "Mixed signals across timeframes"}
```

## Trend Strength

```python
def trend_strength(symbol, timeframe="4h"):
    fd = DataFetcher(symbol, timeframe, limit=100)
    df = fd.fetch_ohlcv()
    highs = df["high"].values.astype(float)
    lows = df["low"].values.astype(float)
    closes = df["close"].values.astype(float)

    n = len(closes)
    higher_highs = sum(1 for i in range(n//2, n) if highs[i] > highs[i-1])
    higher_lows = sum(1 for i in range(n//2, n) if lows[i] > lows[i-1])
    lower_highs = sum(1 for i in range(n//2, n) if highs[i] < highs[i-1])
    lower_lows = sum(1 for i in range(n//2, n) if lows[i] < lows[i-1])

    if higher_highs + higher_lows > lower_highs + lower_lows:
        strength = (higher_highs + higher_lows) / (n // 2)
        return "uptrend", round(strength, 2)
    else:
        strength = (lower_highs + lower_lows) / (n // 2)
        return "downtrend", round(strength, 2)
```

## Decision Table

| 15m Signal | 4h Trend | Verdict | Action |
|------------|----------|---------|--------|
| LONG | Uptrend | CONFIRMED | ENTER with full size |
| LONG | Downtrend | CONTRA-TREND | Skip or reduce size 50% |
| SHORT | Downtrend | CONFIRMED | ENTER with full size |
| SHORT | Uptrend | CONTRA-TREND | Skip or reduce size 50% |
| Any | Neutral | PARTIAL | Enter 50% size, tight stop |
| NEUTRAL | Any | NO SETUP | Wait |

## Usage in technical-analyst

The technical-analyst should call `multi_tf_confirmation(symbol)` and use the verdict:
- CONFIRMED → boost confidence by +0.15
- CONTRA-TREND → reduce confidence by -0.25
- PARTIAL → keep as is
