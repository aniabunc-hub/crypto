# Crypto AI Multi-Agent Trading System

## Project Overview

Это AI-система для анализа криптовалютного рынка и принятия торговых решений.
Все решения принимаются AI-агентами (через LLM), которые анализируют реальные рыночные данные,
обсуждают между собой и приходят к консенсусу.

Архитектура: Primary Agent координирует Subagent-ов, каждый отвечает за свою область.

**Принцип сканирования рынка:** Никогда не ограничивать скан фиксированным списком монет (топ-10/20/30). Лучший сетап может быть на ЛЮБОЙ паре Binance. Сканируем ВСЕ USDT-пары, фильтруем только по минимальной ликвидности (>$1M/24h) для безопасного выхода, а дальше пускаем AI выбирать лучшие сетапы по качеству, а не по рангу объёма.

## Agent Architecture

### Primary: `crypto-trader`
Главный торговый агент. Получает запрос пользователя, распределяет задачи между subagent-ами,
собирает их отчёты и выдаёт финальное торговое решение с обоснованием.

### Subagents

1. **`market-scanner`** — Сканирует рынок: получает реальные OHLCV данные через Binance API (ccxt),
   определяет текущую цену, объём, тренд. Возвращает сырые рыночные данные для других агентов.

2. **`technical-analyst`** — AI-технический анализ: смотрит на график, тренды, уровни поддержки/сопротивления,
   свечные паттерны — но анализирует их через LLM, а не через жёсткие формулы. Принимает решение: LONG/SHORT/NEUTRAL.

3. **`news-sentiment`** — Анализирует новости и настроения рынка: парсит заголовки крипто-новостей,
   оценивает тональность через AI, учитывает фундаментальные события.

4. **`signal-aggregator`** — Собирает мнения всех агентов, оценивает консенсус,
   учитывает риск-менеджмент и выдаёт финальный сигнал с conviction score.

5. **`liquidity-analyst`** — Анализирует глубину стакана (order book) через Binance API.
   Считает спред, bid/ask imbalance, концентрацию ликвидности, проскальзывание (slippage).
   Выдаёт вердикт: SAFE / CAUTION / DANGEROUS. Ни одна сделка не должна исполняться
   без проверки ликвидности.

6. **`funding-analyst`** — Анализирует деривативный слой через Binance Futures API:
   funding rate и open interest. Ловит перегрев leverage и предстоящие сжатия позиций
   (squeeze), что критично для краткосрочного прогноза (15m–4h) и часто спасает от
   входа на вершине под перегретые лонги. Обязателен для горизонтов ≤ 4ч.

7. **`debate-moderator`** — Модерирует дебат между Bull Researcher (LONG) и Bear Researcher (SHORT).
   Организует структурированный спор, взвешивает аргументы обеих сторон, выдаёт вердикт
   (какая сторона убедительнее) перед финальным решением. Обязателен для сигналов confidence > 0.5.
   ⚠️ Должен запускаться **отдельным** subagent-ом (Task `subagent_type: "debate-moderator"`),
   НЕ внутри `crypto-trader`. Получает отчёты аналитиков и возвращает независимый вердикт.

### Workflow

```
User: "Что делать с SOL/USDT?"
  → crypto-trader
    → spawns market-scanner → получает OHLCV, цену, объём
    → spawns technical-analyst → анализирует график (LLM)
    → spawns news-sentiment → проверяет новости
     → spawns liquidity-analyst → проверяет стакан
     → spawns funding-analyst → funding rate + open interest (перегрев leverage)
     → spawns debate-moderator → Bull vs Bear дебат (3 раунда)
    → spawns signal-aggregator → собирает всё + вердикт дебата, выдаёт решение
  → crypto-trader выдаёт ответ пользователю
```

## Data Sources

- **Binance API** (через `ccxt`) — OHLCV, текущая цена, тикер, order book, funding rate, open interest
- **Crypto News** — через `webfetch` (TradingView, CoinDesk, CoinTelegraph)
- **On-chain** — volume anomaly proxy; в будущем CryptoQuant / Glassnode API
- **Симуляция** (если API недоступен) — `DataFetcher` в `core/data_fetcher.py`

## Signals Format

Все subagent-ы возвращают единый формат:
```json
{
  "agent": "name",
  "signal": "LONG" | "SHORT" | "NEUTRAL",
  "confidence": 0.0-1.0,
  "reasoning": "AI reasoning text",
  "details": { ... }
}
```

## Critical Rule: Auto-Add to Frontend

После любого анализа рынка (LONG/SHORT рекомендации) я ОБЯЗАН:
1. Немедленно добавить эти рекомендации во фронтенд (`/api/recommend`) через запись в `app.py:analyze_symbol()` или прямой вызов API
2. Перезапустить Flask, чтобы изменения вступили в силу
3. Написать пользователю "Добавил во фронтенд, жми EXECUTE"

Без этого — считай, что рекомендации не существует.

## Critical Rule: Separate Debate-Moderator Agent

Для сигналов с `confidence > 0.5` дебат Bull vs Bear **ОБЯЗАН** проводиться отдельным
subagent-ом `debate-moderator`, запущенным через Task-тул (`subagent_type: "debate-moderator"`).

**ЗАПРЕЩЕНО** проводить дебат внутри `crypto-trader` или `technical-analyst` — иначе теряется
независимость Bull/Bear сторон и структура 3 раундов (Opening → Rebuttals → Verdict).

Правильный порядок (канон):
1. `crypto-trader` спавнит аналитиков (market-scanner, technical-analyst, news-sentiment, liquidity-analyst, funding-analyst)
2. `crypto-trader` спавнит **отдельный** `debate-moderator`, передавая ему отчёты аналитиков
3. `debate-moderator` проводит 3-раундовый спор и выдаёт вердикт (bull_case / bear_case / winner / signal / confidence)
4. `crypto-trader` спавнит `signal-aggregator`, который взвешивает ВСЕ мнения, **включая вердикт debate-moderator**
5. только после этого рекомендации идут во фронтенд

Вердикт `debate-moderator` должен быть вписан в поле `agents["debate-moderator"]` каждой
рекомендации, передаваемой в `/api/override_ai` — для честного скоринга.

## Critical Rule: 100% REAL DATA — НИКАКИХ СИМУЛЯЦИЙ И ФОЛБЭКОВ

Суть приложения — проверить, насколько точны прогнозы AI-агентов на **реальном** рынке.
Поэтому система ОБЯЗАНА работать только с реальными данными Binance. Это жёсткое требование.

**КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО:**
- Любая **симуляция** рыночных данных (симулированные OHLCV, сгенерированные цены,
  random-walk котировки, фейковые графики). Функции вроде `_simulate_ohlcv` не должны
  существовать — при недоступности биржи код обязан **выбрасывать ошибку**, а не рисовать фейк.
- Любые **фолбэки на выдуманные цены**: статические таблицы цен (типа `BASE_PRICES`),
  замена цены на `100`/`80.34`/entry-price при неудачном fetch, «последняя известная»
  подмена реального значения выдумкой.
- Подмена реальной цены закрытия — именно по ней проверяется точность прогноза агентов.

**ОБЯЗАТЕЛЬНО (для ВСЕХ агентов — market-scanner, technical-analyst, news-sentiment,
liquidity-analyst, funding-analyst, debate-moderator, signal-aggregator, crypto-trader):**
1. Текущая цена (вход) берётся только из Binance (`price_for` / `ccxt.fetch_ticker`).
2. OHLCV для анализа — только реальный `fetch_ohlcv` через `DataFetcher` (ccxt).
3. Цена закрытия (выход) — только реальный `price_for` на момент закрытия. Именно она
   используется, чтобы начислить P&L и оценить, был ли прогноз агента верным.
4. Если Binance временно недоступен — агент/код сообщает об ошибке и ждёт реальных данных,
   НЕ придумывая значения.

**ЕДИНСТВЕННОЕ исключение — визуальное:** стартовый баланс `$100` — это только условная
ставка для пользователя (показать «сколько бы он заработал, следуя прогнозам»). Это НЕ цена
и не рыночные данные, поэтому симуляцией не является. Все P&L считаются по реальным ценам.

Нарушение этого правила = некорректная работа системы. Любое появление симуляции/фолбэка
в коде (`data_fetcher.py`, `trade_manager.py`, `app.py`) должно быть немедленно удалено.

## Project Structure

```
crypto/
├── AGENTS.md              # Этот файл
├── .opencode/
│   ├── opencode.json      # Конфигурация opencode
│   ├── agent/             # Определения AI-агентов
│   │   ├── crypto-trader.md
│   │   ├── market-scanner.md
│   │   ├── technical-analyst.md
│   │   ├── news-sentiment.md
│   │   ├── signal-aggregator.md
│   │   └── liquidity-analyst.md
│   └── skills/            # Навыки агентов
│       ├── crypto-analysis/SKILL.md
│       ├── market-data/SKILL.md
│       ├── news-analysis/SKILL.md
│       ├── risk-management/SKILL.md
│       ├── liquidity-analysis/SKILL.md
│       ├── funding-analysis/SKILL.md
│       ├── onchain-analysis/SKILL.md
│       ├── multi-timeframe/SKILL.md
│       ├── exit-strategies/SKILL.md
│       ├── pandas-ta/SKILL.md
│       └── risk-management/SKILL.md
├── core/
│   ├── data_fetcher.py    # Получение OHLCV (Binance / симуляция)
│   └── trade_manager.py   # Управление трейдами и скоринг
├── app.py                 # Flask UI (только управление трейдами)
├── config.py              # Настройки
├── AGENTS.md              # Архитектура AI-агентов
└── requirements.txt       # Зависимости
```
