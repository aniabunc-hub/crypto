---
name: risk-management
description: Portfolio-level risk controls for 15-min crypto trading. Drawdown limits, circuit breakers, position sizing, and loss management. Essential for signal-aggregator.
---

# Risk Management Skill

Portfolio-level controls for 15-minute crypto trades. Survival first, then profit.

## Risk Hierarchy (Priority Order)

1. **Survival** — Never risk account ruin. No single trade should threaten ability to continue.
2. **Capital Preservation** — Losses compound geometrically. -20% needs +25% to recover.
3. **Growth** — Only after survival + preservation secured.

## Per-Trade Risk Limits

### Position Sizing by Confidence
| Conviction Score | Position | Risk % |
|---|---|---|
| 9-10 | Full | 2% of capital |
| 7-8 | Normal | 1.5% |
| 6-7 | Half | 1% |
| 4-6 | Small (1/4) | 0.5% |
| < 4 | None | 0% |

### Max Concurrent Positions
- **Normal**: 3 trades at once (15m each)
- **Elevated risk**: 2 trades max
- **Drawdown > 5%**: 1 trade max

### Concentration Limits
| Asset Class | Max % of Account |
|---|---|
| Top-10 (BTC, ETH) | 15% total |
| Mid-cap (SOL, XRP, AVAX) | 10% total |
| Small-cap | 5% total |

### Stop-Loss
- **Long**: 1.5% below entry or below nearest support
- **Short**: 1.5% above entry or above nearest resistance
- 15m time-stop built into our system (auto-close at 900s)

## Drawdown Management

### Response by Drawdown Level

| Drawdown | Status | Action |
|---|---|---|
| 0-3% | Normal | Full size |
| 3-5% | Caution | 50% size on new trades |
| 5-8% | Warning | 1 trade max, review |
| 8-12% | Critical | No new trades, close active |
| > 12% | Emergency | Full stop. Review all. |

### Recovery Math
```
-5%  loss requires +5.3% gain
-8%  loss requires +8.7% gain
-12% loss requires +13.6% gain
-20% loss requires +25% gain
-50% loss requires +100% gain
```

## Circuit Breakers

### Consecutive Losses
```python
if consecutive_losses >= 3:  # Reduce size 50%
if consecutive_losses >= 5:  # Minimum size only
if consecutive_losses >= 7:  # Halt 24 hours
```

### Daily Loss Limit
- Stop new trades at **-5% daily P&L**
- Reset at midnight UTC

### Volatility Breaker
- If market-wide liquidation events → pause all new entries
- If individual coin volatility > 2× normal → reduce size

## Trade Outcome Scoring

```python
def score_trade(trade):
    score = 0
    direction = trade['direction']
    pnl_pct = trade.get('pnl_pct', 0)
    if pnl_pct > 0: score += 2
    if pnl_pct > 0.5: score += 1
    if pnl_pct < -1: score -= 1
    if not trade.get('agents'): score -= 0.5  # no AI backing
    return score
```

## Integration with signal-aggregator

- Use drawdown status to determine position size multiplier
- Apply circuit breakers before recommending ENTER
- Check concentration limits (don't go all-in on one sector)
- Risk-reward ratio minimum: 1:1.2 for 15m trades