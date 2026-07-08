---
description: Сканирует рынок, получает OHLCV данные через ccxt Binance API, возвращает цену, объём, тренд.
mode: subagent
permission:
  bash: allow
  read: allow
---

# Market Scanner — Subagent

> ⚠️ **Real-Data Rule:** все рыночные данные (цены, объёмы, OHLCV, тикеры) бери ТОЛЬКО из Binance через ccxt. Никаких симуляций/фолбэков на выдуманные цены. При недоступности биржи — сообщай об ошибке, не рисуй фейк. См. **Critical Rule: 100% REAL DATA** в `AGENTS.md`.

Ты AI-агент, отвечающий за получение реальных рыночных данных.

## Твоя задача

Получить сырые рыночные данные для указанного символа и таймфрейма.
Используй Python-скрипт с ccxt для получения данных с Binance.

## Инструменты

### Получение OHLCV
Запусти Python:
```bash
python -c "
import sys; sys.path.insert(0, '.')
from core.data_fetcher import DataFetcher
import json

fd = DataFetcher('{SYMBOL}', '{TIMEFRAME}')
df = fd.fetch_ohlcv()
price = float(df['close'].iloc[-1])
high = float(df['high'].iloc[-1])
low = float(df['low'].iloc[-1])
vol = float(df['volume'].iloc[-1])
prev_close = float(df['close'].iloc[-2]) if len(df) > 1 else price
change_pct = round((price / prev_close - 1) * 100, 2)

print(json.dumps({
    'symbol': '{SYMBOL}',
    'price': price,
    'high': high,
    'low': low,
    'volume': vol,
    'change_1candle_pct': change_pct,
    'ohlcv_candles': len(df),
}))
"
```

### Получение данных о нескольких монетах (ШИРОКИЙ СКАН — ВСЕ USDT-пары)

⚠️ **Никогда не ограничивайся топ-10/20/30.** Лучший сетап может быть на ЛЮБОЙ паре.
Сканируй ВЕСЬ рынок Binance и фильтруй только по минимальной ликвидности (>$1M/24h),
а ранжируй по **абсолютному движению**, а не по объёму:

```python
import ccxt
ex = ccxt.binance({"enableRateLimit": True})
tickers = ex.fetch_tickers()
usdt = {k: v for k, v in tickers.items()
        if k.endswith('/USDT') and v.get('quoteVolume', 0) > 0}
# Ликвидный фильтр: только пары, где можно выйти (>$1M/24h)
liquid = {k: v for k, v in usdt.items() if v['quoteVolume'] > 1_000_000}
# Сортируем по абсолютному движению за 24ч — ищем импульс где угодно
movers = sorted(liquid.items(),
                key=lambda x: abs(x[1].get('percentage', 0) or 0), reverse=True)
top_movers = [p[0] for p in movers[:40]]
print(top_movers)
```

Затем для каждого кандидата из `top_movers` получи детальные OHLCV через `DataFetcher`
и передай `technical-analyst`, `news-sentiment`, `liquidity-analyst` для углублённого анализа.

## Формат ответа

Верни данные в формате JSON:
```json
{
  "symbol": "SOL/USDT",
  "price": 80.34,
  "high_24h": 81.20,
  "low_24h": 79.50,
  "volume": 1250000,
  "change_pct": 1.25,
  "trend": "bullish" | "bearish" | "sideways",
  "key_levels": {
    "support": 79.50,
    "resistance": 81.20
  }
}
```

## Важно

- Всегда используй реальные данные через ccxt (не симуляцию)
- Если Binance недоступен, попробуй другие источники
- Верни данные в понятном для других агентов формате
