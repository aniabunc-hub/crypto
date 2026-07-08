---
name: exit-strategies
description: Systematic exit rules for 15-min crypto trades. Stop-loss placement, trailing stops, take-profit scaling, and signal-based exits.
---

# Exit Strategies for 15-Minute Trades

Entries are easy, exits determine profit. Every 15m trade must have three exits defined BEFORE entry: stop loss, take profit, and time stop.

## Exit Types

### 1. Time Stop (Primary — 15m trades)
Our system auto-closes at 900 seconds. This is your primary exit. Do NOT override it by closing early unless:
- Stop loss is hit (price moves > 1.5% against you before timer)
- Take profit reached (price moves > 1.5% in your favor)
- Circuit breaker triggered (3+ consecutive losses)

### 2. Stop Loss (Risk Management Exit)
```python
from core.data_fetcher import DataFetcher

def calculate_stop(symbol, direction, entry_price, timeframe='15m'):
    """ATR-based stop for 15m trades."""
    fd = DataFetcher(symbol, timeframe, limit=14)
    df = fd.fetch_ohlcv()
    highs = df['high'].values.astype(float)
    lows = df['low'].values.astype(float)

    # Simple ATR
    ranges = [highs[i] - lows[i] for i in range(-14, 0)]
    atr = sum(ranges) / len(ranges)

    if direction == 'LONG':
        return entry_price - (atr * 1.5)  # 1.5x ATR below entry
    else:
        return entry_price + (atr * 1.5)  # 1.5x ATR above entry
```

### 3. Take Profit (Scaled Exits)

For 15m trades, simple tiered approach:

```python
def take_profit_levels(entry_price, direction, risk):
    """Risk = entry - stop_loss for LONG."""
    if direction == 'LONG':
        tp1 = entry_price + (risk * 1.5)  # 1.5:1 R:R
        tp2 = entry_price + (risk * 3.0)  # 3:1 R:R
    else:
        tp1 = entry_price - (risk * 1.5)
        tp2 = entry_price - (risk * 3.0)
    return tp1, tp2
```

For our UI-based system where trades auto-close at 15 minutes:
- **15m scalp**: set TP at 1:1.5 R:R, CLOSE at timer
- **If price hits TP1 early**: manual close via X button
- **If price hits TP2**: DEFINITELY close (rare in 15m)

### 4. Trailing Stop (Advanced)

```python
def percentage_trail(entry, highest_price, trail_pct=0.01):
    """Trail stop 1% below highest price (for LONG)."""
    stop = highest_price * (1 - trail_pct)
    return max(stop, entry * 0.985)  # never below 1.5% loss
```

## 15m Exit Checklist

Before pressing EXECUTE, verify:

1. **Stop loss is defined**: 1.5× ATR or 1.5% fixed
2. **Time stop is the safety net**: 15m auto-close
3. **Take profit is realistic**: 0.5-1.5% for 15m timeframe
4. **Liquidity checked**: can you exit? (see liquidity-analysis)
5. **No pending news**: avoid entering before major events

## Exit by Signal Type

| Signal Source | Exit Strategy |
|---|---|
| AI agent (high conf) | Trust timer, TP at 1:2 R:R |
| Formula (medium conf) | Aggressive TP at 1:1.5, tighter SL |
| NEUTRAL agent consensus | Don't enter |

## Integration

- **signal-aggregator** should include suggested SL/TP in its output
- **liquidity-analyst** must confirm exit liquidity exists
- **risk-management** circuit breakers override all exits (forced close)