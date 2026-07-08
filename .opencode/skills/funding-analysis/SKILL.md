---
name: funding-analysis
description: Use when you need to check funding rates and open interest for perpetual futures. High positive funding often precedes corrections — a strong counter-signal missing from pure technical analysis.
---

# Funding Rate / Open Interest Skill

Analyze funding rates and open interest for perpetual futures on Binance. Funding rate shows whether long or short positions are paying to stay open — extreme values signal crowded trades and potential reversals.

## Getting Funding Rate Data

```python
import ccxt, time

ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "future"}})

# Current funding rate
symbol = "SOL/USDT"
try:
    funding = ex.fetch_funding_rate(symbol)
    rate = funding["fundingRate"]        # e.g. 0.0001 (0.01%)
    next_time = funding["fundingTime"]   # next funding timestamp
except:
    # Try perpetual symbol format
    perp_symbol = symbol.replace("/", "") + "USDT"
    funding = ex.fetch_funding_rate(perp_symbol)
    rate = funding["fundingRate"]
```

## Historical Funding Rates

```python
# Last 100 funding intervals (~8.3 days of 8h funding)
rates = ex.fetch_funding_rate_history(symbol, limit=100)
avg_rate = sum(r["fundingRate"] for r in rates) / len(rates)
max_rate = max(r["fundingRate"] for r in rates)
min_rate = min(r["fundingRate"] for r in rates)
```

## Open Interest

```python
oi = ex.fetch_open_interest(symbol)
oi_value = oi["openInterestValue"]  # in USDT
oi_contracts = oi["openInterestAmount"]  # in contracts
```

## Key Metrics

### Funding Rate Interpretation

| Rate | Signal | Action |
|------|--------|--------|
| > 0.05% | Extremely bullish crowd | STRONG counter-SHORT signal |
| 0.01 - 0.05% | Mildly bullish | Caution on LONG |
| -0.01 - 0.01% | Neutral | No funding signal |
| -0.05 - -0.01% | Mildly bearish | Caution on SHORT |
| < -0.05% | Extremely bearish crowd | STRONG counter-LONG signal |

### Funding Divergence

```python
# If funding is very positive but price is dropping = bears fighting back = possible reversal up
# If funding is very negative but price is rising = shorts getting crushed = squeeze incoming
# If funding and price align = trend has room to run
```

### Open Interest Trend

```python
oi_history = ex.fetch_open_interest_history(symbol, "1h", limit=24)
oi_vals = [o["openInterestValue"] for o in oi_history]
oi_change = (oi_vals[-1] / oi_vals[0] - 1) * 100
# OI rising + price rising = strong trend
# OI rising + price falling = distribution starting
# OI falling = trend exhaustion
```

## Integration with Trading Signal

- LONG signal + funding > 0.05% → REDUCE confidence (crowded long)
- SHORT signal + funding < -0.05% → REDUCE confidence (crowded short)
- LONG signal + funding < -0.05% → INCREASE confidence (short squeeze potential)
- SHORT signal + funding > 0.05% → INCREASE confidence (long liquidation cascade)

## Example: Full Analysis

```python
def analyze_funding(symbol):
    ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "future"}})
    try:
        fr = ex.fetch_funding_rate(symbol)
        oi = ex.fetch_open_interest(symbol)
        rate = fr["fundingRate"] * 100  # to percent
        return {
            "funding_rate_pct": round(rate, 4),
            "open_interest_usdt": round(oi["openInterestValue"], 0),
            "funding_signal": "crowded_long" if rate > 0.05 else "crowded_short" if rate < -0.05 else "neutral",
            "verdict": "counter_shorts" if rate > 0.03 else "counter_longs" if rate < -0.03 else "neutral"
        }
    except:
        # Try spot-only pair — no futures
        return {"funding_rate_pct": None, "open_interest_usdt": None, "funding_signal": "no_futures", "verdict": "neutral"}
```
