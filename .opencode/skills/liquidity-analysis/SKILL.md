---
name: liquidity-analysis
description: Use when you need to analyze the order book depth, bid/ask imbalance, spread, slippage, and liquidity for a cryptocurrency pair. Critical for assessing real trade viability and slippage risk. Integrated with Binance CLOB model.
---

# Liquidity / Order Book Skill

Analyze order book depth for CEX crypto pairs via Binance (ccxt) and provide trade viability assessment. Thin books = high slippage = useless signals.

## Quick Analysis

```bash
python -c "
import ccxt, json
ex = ccxt.binance({'enableRateLimit': True})
ob = ex.fetch_order_book('SOL/USDT', 20)
bids, asks = ob['bids'], ob['asks']
best_bid, best_ask = bids[0][0], asks[0][0]
spread = round((best_ask - best_bid) / best_bid * 100, 4)
bid_vol = round(sum(b[1] for b in bids), 2)
ask_vol = round(sum(a[1] for a in asks), 2)
imbalance = round((bid_vol - ask_vol) / (bid_vol + ask_vol) if (bid_vol + ask_vol) else 0, 4)
top3_bid = round(sum(b[1] for b in bids[:3]) / bid_vol if bid_vol else 0, 3)
print(json.dumps({'spread_pct': spread, 'imbalance': imbalance, 'bid_vol': bid_vol, 'ask_vol': ask_vol, 'top3_concentration': top3_bid}, indent=2))
"
```

## Metrics

### Spread (в процентах)
```python
spread_pct = ((best_ask - best_bid) / best_bid) * 100
```
- < 0.01% = tight (BTC, ETH, SOL)
- 0.01-0.05% = acceptable
- 0.05-0.1% = warning
- > 0.1% = DANGEROUS — slippage will eat profit on 15m trade

### Bid/Ask Imbalance
```python
imbalance = (bid_vol - ask_vol) / (bid_vol + ask_vol)
# +1 = all bids (buy pressure), -1 = all asks (sell pressure)
```
- > +0.3 = strong buy-side wall (bullish confirmation for LONG)
- < -0.3 = strong sell-side wall (bearish confirmation for SHORT)
- Near 0 = balanced — no edge from order book

### Slippage for Market Order
```python
def slippage_for_size(order_book, side, size_usdt):
    orders = order_book["asks"] if side == "buy" else order_book["bids"]
    filled, cost = 0, 0
    best = orders[0][0]
    for price, amount in orders:
        notional = price * amount
        if filled + notional >= size_usdt:
            needed = size_usdt - filled
            cost += needed
            filled = size_usdt
            break
        filled += notional; cost += notional
    if filled < size_usdt: return None  # insufficient
    avg_price = cost / (filled / best)
    return abs(avg_price - best) / best * 100  # slippage in %
```

### Top-3 Concentration
```python
top3 = sum(b[1] for b in bids[:3]) / total_bid
# > 0.5 = spoofable thin liquidity
# < 0.3 = organic depth
```

## Composite Liquidity Score (0–100)

```python
def liquidity_score(symbol):
    ex = ccxt.binance()
    ob = ex.fetch_order_book(symbol, 20)
    bids, asks = ob['bids'], ob['asks']
    bb, ba = bids[0][0], asks[0][0]
    spread = (ba - bb) / bb * 100
    bv = sum(b[1] for b in bids)
    av = sum(a[1] for a in asks)
    imb = (bv - av) / (bv + av) if (bv + av) else 0
    tvl = bv * bb  # bid side USD depth

    depth_s = min(40, int(40 * (min(tvl, 1e6) / 1e6)))
    spread_s = max(0, 30 - int(spread * 200))
    conc_s = max(0, 15 - int(sum(b[1] for b in bids[:3]) / (bv + 0.0001) * 20))
    imb_s = 15 if abs(imb) > 0.3 else 10 if abs(imb) > 0.1 else 5
    return min(100, depth_s + spread_s + conc_s + imb_s)
```

## Risk Flags

```python
flags = []
if spread > 0.1:      flags.append('WIDE_SPREAD')
if tvl < 1000:        flags.append('THIN_LIQUIDITY')
if top3 > 0.5:        flags.append('SHALLOW_BOOK')
if ticker.get('percentage', 0) > 5: flags.append('HIGH_VOLATILITY')
```

## Position Sizing from Liquidity

| Trade Style | Max Slippage | Max % of Book Depth |
|---|---|---|
| 15m scalp | 0.3% (30 bps) | 2% |
| 1h swing | 1% (100 bps) | 5% |

```python
def max_position_from_depth(order_book, max_slippage=0.003):
    size = 100  # testing amount USDT
    while slippage_for_size(order_book, 'buy', size) < max_slippage * 100:
        size *= 1.5
        if size > 100000: break
    return size / 1.5
```

## Verdict for signal-aggregator

| Score | Verdict | Impact |
|---|---|---|
| 0-20 | DANGEROUS | Cancel trade regardless of signal |
| 20-40 | CAUTION | 50% position size |
| 40-60 | OK | Normal size |
| 60-100 | SAFE | Full size, signal confirmed |