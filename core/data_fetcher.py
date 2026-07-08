import numpy as np
import pandas as pd

try:
    import ccxt
    CCXT_AVAILABLE = True
except ImportError:
    CCXT_AVAILABLE = False


class DataFetcher:
    def __init__(self, symbol="SOL/USDT", timeframe="15m", limit=100):
        self.symbol = symbol
        self.timeframe = timeframe
        self.limit = limit
        self.exchange = None
        self._init_exchange()

    def _init_exchange(self):
        if CCXT_AVAILABLE:
            try:
                self.exchange = ccxt.binance({
                    "enableRateLimit": True,
                    "options": {"defaultType": "spot"},
                })
                self.exchange.load_markets()
            except Exception as e:
                print(f"[DataFetcher] CCXT init error: {e}")
                self.exchange = None

    def fetch_ohlcv(self) -> pd.DataFrame:
        if not self.exchange:
            raise RuntimeError(
                "Binance exchange unavailable — cannot fetch real OHLCV (simulation disabled)"
            )
        raw = self.exchange.fetch_ohlcv(
            self.symbol, self.timeframe, limit=self.limit
        )
        df = pd.DataFrame(
            raw, columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        return df

    def get_current_price(self) -> float:
        if not self.exchange:
            raise RuntimeError(
                "Binance exchange unavailable — cannot fetch real price (simulation disabled)"
            )
        ticker = self.exchange.fetch_ticker(self.symbol)
        return ticker["last"]
