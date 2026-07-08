---
name: order-flow-analysis
description: Use when you need to analyze real-time order flow: CVD (Cumulative Volume Delta), aggressive buy/sell volume, large trade detection, iceberg orders, bid/ask imbalance, and order flow direction/strength. Essential for 15m-4h horizon to spot absorption, exhaustion, and institutional footprints.
---

# Order Flow Analysis Skill

Analyze real-time order flow data from Binance WebSocket streams to detect institutional activity, absorption, exhaustion, and flow direction.

## Data Source

The `OrderFlowEngine` (in `core/order_flow_engine.py`) maintains a live connection to Binance WebSocket streams (`@trade` + `@depth@100ms`) for configured symbols. It computes:

- **CVD (Cumulative Volume Delta)** — net aggressive buy vs sell volume
- **Aggressive Buy/Sell Volume (5m window)** — who's in control right now
- **Large Trade Detection** — trades > 3× average size (institutional footprint)
- **Iceberg Order Detection** — repeated similar-sized trades at same price within 2s
- **Bid/Ask Imbalance (top 10 levels)** — resting liquidity pressure
- **Spread (bps)** — execution cost proxy
- **Flow Direction & Strength** — "bullish"/"bearish"/"neutral" with 0-1 confidence

## How to Access (from any agent)

```python
# In your agent's bash tool:
from core.order_flow_engine import get_order_flow_engine

# Initialize with your symbols (call once per session)
engine = get_order_flow_engine(["BTCUSDT", "ETHUSDT", "SOLUSDT", "APEUSDT", "KMNOUSDT"])

# Get snapshot for a symbol
snap = engine.get_snapshot("APEUSDT")
if snap:
    print(f"CVD_5m: {snap.cvd_5m:.2f}")
    print(f"Flow: {snap.flow_direction} ({snap.flow_strength:.2f})")
    print(f"Imbalance: {snap.bid_ask_imbalance:.2f}")
    print(f"Large trades (5m): {snap.large_trades_count_5m}")
    print(f"Iceberg suspected: {snap.iceberg_suspected}")
    print(f"Spread: {snap.spread_bps:.1f} bps")
```

## Interpreting the Signals

| Signal | Bullish Reading | Bearish Reading | Neutral |
|--------|----------------|-----------------|---------|
| **CVD_5m** | > 0 (aggressive buying) | < 0 (aggressive selling) | ≈ 0 |
| **Flow Direction** | "bullish" + strength > 0.5 | "bearish" + strength > 0.5 | "neutral" |
| **Bid/Ask Imbalance** | > 1.3 (bids heavy) | < 0.7 (asks heavy) | 0.8-1.2 |
| **Large Trades (5m)** | Many on buy side | Many on sell side | Few/balanced |
| **Iceberg Suspected** | Buy-side absorption | Sell-side absorption | False |
| **Spread** | < 5 bps (tight) | > 20 bps (wide) | 5-20 bps |

## Key Patterns for 15m-4h Horizon

### 1. **Absorption (Support/Resistance Holding)**
- Price tests a level → CVD flattens/stops → Large trades on opposite side → Price reverses
- **Signal**: CVD_5m stalls at level + large counter-trend trades + imbalance shifts

### 2. **Exhaustion (Trend Ending)**
- Price makes new high/low → CVD diverges (lower high in CVD at price high) → Flow strength drops
- **Signal**: Price ↑, CVD_5m ↓ + flow_strength drops < 0.3

### 3. **Aggressive Breakout**
- Price breaks level → CVD_5m spikes sharply in breakout direction → Large trades in direction → Imbalance confirms
- **Signal**: CVD_5m spike > 2σ + large_trades_count spike + imbalance > 1.5

### 4. **Iceberg Absorption (Institutional Accumulation/Distribution)**
- Price sideways at level → Iceberg suspected = True + many similar-sized trades at same price → CVD accumulates in one direction
- **Signal**: iceberg_suspected + CVD_5m trending + price stable

### 5. **Delta Divergence (Reversal Warning)**
- Price makes higher high → CVD makes lower high (buyers weakening)
- Price makes lower low → CVD makes higher low (sellers weakening)
- **Signal**: Visual divergence between price chart and CVD_5m trend

## Integration with Technical Analysis

| Technical Signal | Order Flow Confirmation | Action |
|------------------|------------------------|--------|
| Breakout above resistance | CVD_5m spike + large buys + bullish flow | **ENTER LONG** (high confidence) |
| Pullback to support | CVD stalls + buy-side iceberg + bid-heavy | **ENTER LONG** (absorption) |
| RSI overbought + price at resistance | CVD diverging down + bearish flow + ask-heavy | **SHORT / EXIT LONG** |
| Trend continuation | CVD trending with price + consistent flow direction | **HOLD / ADD** |
| Range breakout failure | CVD spike reverses + large opposite trades | **FADE / REVERSE** |

## Risk Management with Order Flow

- **Wide spread (>20 bps)** → reduce position size 50% (execution risk)
- **Iceberg on opposite side of your trade** → tighten stop / reduce size
- **CVD divergence against your position** → move stop to breakeven
- **Flow strength < 0.3** → chop zone, avoid new entries

## Quick-Start Code for Agents

```bash
python -c "
from core.order_flow_engine import get_order_flow_engine
engine = get_order_flow_engine(['APEUSDT', 'KMNOUSDT', 'LDOUSDT'])
import time; time.sleep(2)  # let WS connect
for s in ['APEUSDT', 'KMNOUSDT', 'LDOUSDT']:
    snap = engine.get_snapshot(s)
    if snap:
        print(f'{s}: CVD5m={snap.cvd_5m:.0f} flow={snap.flow_direction}({snap.flow_strength:.2f}) '
              f'imb={snap.bid_ask_imbalance:.2f} large={snap.large_trades_count_5m} ice={snap.iceberg_suspected}')
"
```

## Starting the Engine

The engine is a **singleton**. First call to `get_order_flow_engine(symbols)` starts the background WebSocket thread. Subsequent calls return the same instance.

**Important**: Call it once with ALL symbols you'll need during the session. Adding symbols later requires restart.

```python
# At start of analysis session:
engine = get_order_flow_engine(["BTCUSDT", "ETHUSDT", "SOLUSDT", "APEUSDT", "KMNOUSDT", "LDOUSDT"])
# ... later in same session ...
snap = engine.get_snapshot("APEUSDT")
```

## Shutdown

At end of session (or on error):
```python
from core.order_flow_engine import shutdown_order_flow_engine
shutdown_order_flow_engine()
```

## Performance Notes

- Rolling window: 5000 trades / symbol (≈ 5-15 min depending on activity)
- CVD series: 300 data points (5 min at 1s resolution)
- Memory: ~2-5 MB per symbol
- Latency: WS → engine < 50ms, `get_snapshot()` < 1ms
- Thread-safe: `get_snapshot()` uses RLock, safe from async WS thread