# AI Crypto Multi-Agent Trading System

AI-система для анализа криптовалютного рынка. Торговые решения принимаются AI-агентами через LLM (opencode subagents), которые анализируют реальные рыночные данные с Binance и приходят к консенсусу.

---

## Архитектура

```
User запрос ("Что делать с SOL/USDT?")
  → opencode primary agent (crypto-trader)
    → market-scanner (OHLCV с Binance)
    → technical-analyst (AI-анализ графика)
    → news-sentiment (новости и тональность)
    → signal-aggregator (консенсус + риск-менеджмент)
  → Фронтенд (авто-обновление рекомендаций)
```

### AI-агенты (opencode subagents)

| Агент | Роль |
|---|---|
| `crypto-trader` | Главный — координирует, выдаёт финальное решение |
| `market-scanner` | Получает OHLCV, цену, объём с Binance (ccxt) |
| `technical-analyst` | Анализирует график через LLM (LONG/SHORT/NEUTRAL) |
| `news-sentiment` | Парсит крипто-новости, оценивает тональность |
| `signal-aggregator` | Собирает мнения, управляет рисками, выдаёт сигнал |

---

## Веб-интерфейс (Flask)

Запуск: `python app.py` → `http://127.0.0.1:5000`

### Возможности

- **Сканирование топ-10 монет** с Binance (авто-скан каждые 60с)
- **Топ-3 рекомендации** с кнопками EXECUTE LONG/SHORT
- **Множественные активные трейды** — можно запустить все 3 одновременно
- **Live-цены** — обновление P&L каждые 2 секунды
- **15-минутные таймеры** с авто-закрытием
- **Agent Scores** — отслеживание точности каждого агента
- **Trade History** — полная история с P&L

### REST API

| Endpoint | Метод | Описание |
|---|---|---|
| `/api/recommend` | GET | Топ-3 рекомендации (формула или AI override) |
| `/api/override_ai` | POST | Установка AI-рекомендаций (из opencode) |
| `/api/clear_ai` | POST | Сброс AI-рекомендаций |
| `/api/execute` | POST | Открытие трейда |
| `/api/close_trade` | POST | Закрытие трейда |
| `/api/status` | GET | Активные трейды, история, статистика |
| `/api/scores` | GET | Скоры агентов |
| `/api/live_prices` | GET | Текущие цены для списка символов |
| `/api/check_expired` | POST | Принудительная проверка просрочек |

---

## Структура проекта

```
crypto/
├── AGENTS.md                 # Полная архитектура AI-агентов
├── app.py                    # Flask сервер + REST API
├── config.py                 # Настройки (SYMBOL, TIMEFRAME)
├── requirements.txt          # Зависимости
├── core/
│   ├── data_fetcher.py       # OHLCV с Binance / симуляция
│   └── trade_manager.py      # Трейды, скоринг, сохранение
├── .opencode/
│   ├── opencode.json         # Конфигурация opencode
│   ├── agent/                # Определения AI-агентов
│   │   ├── crypto-trader.md
│   │   ├── market-scanner.md
│   │   ├── technical-analyst.md
│   │   ├── news-sentiment.md
│   │   └── signal-aggregator.md
│   └── skills/
│       ├── market-data/
│       ├── crypto-analysis/
│       ├── news-analysis/
│       └── risk-management/
├── templates/
│   └── index.html            # Веб-интерфейс
├── agent_scores.json         # Скоры агентов
└── trades.json               # История трейдов
```

---

## Быстрый старт

```bash
pip install -r requirements.txt
python app.py
# Открыть http://127.0.0.1:5000
```

Через opencode:
```
Что делать с SOL/USDT?
Сканируй топ-5 монет
Анализируй BTC/USDT
```
