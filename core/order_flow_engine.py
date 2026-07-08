"""
Order Flow Engine — Real-time Binance WebSocket client for tape reading.
Maintains local L2 order book, CVD (Cumulative Volume Delta), aggressive volume,
large trade / iceberg detection. Thread-safe API for agents.
"""
import asyncio
import json
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Optional, List
import websockets
import ccxt

# ─── Configuration ───
WS_URL = "wss://stream.binance.com:9443/ws"
RECONNECT_DELAY = 5
MAX_TRADE_HISTORY = 5000          # rolling window for CVD / agg volume
LARGE_TRADE_MULTIPLIER = 3.0      # trade size > avg * mult = "large"
ICEBERG_DETECTION_WINDOW = 50     # trades to analyze for iceberg pattern
DEPTH_LEVELS = 20                 # local L2 book depth to maintain

@dataclass
class TradeEvent:
    """Single trade from Binance @trade stream."""
    timestamp: int        # ms
    price: float
    quantity: float
    is_buyer_maker: bool  # True = aggressive SELL (taker sells), False = aggressive BUY
    trade_id: int

@dataclass
class OrderFlowSnapshot:
    """Current order flow state for a symbol."""
    symbol: str
    timestamp: int
    # CVD & aggressive volume
    cvd: float                        # cumulative volume delta (buy_vol - sell_vol)
    cvd_5m: float                     # CVD over last 5 min
    cvd_1m: float                     # CVD over last 1 min
    aggressive_buy_vol_5m: float
    aggressive_sell_vol_5m: float
    # Large trades / iceberg
    large_trades_count_5m: int
    largest_trade_5m: float
    iceberg_suspected: bool
    iceberg_side: str                 # "buy" | "sell" | "none"
    large_buy_volume_5m: float
    large_sell_volume_5m: float
    # L2 book imbalance (top 10 levels)
    bid_ask_imbalance: float          # sum(bids[0:10]) / sum(asks[0:10])
    spread_bps: float
    # Order flow direction
    flow_direction: str               # "bullish" | "bearish" | "neutral"
    flow_strength: float              # 0.0-1.0

@dataclass
class SymbolState:
    """Per-symbol internal state."""
    trades: deque = field(default_factory=lambda: deque(maxlen=MAX_TRADE_HISTORY))
    bids: Dict[float, float] = field(default_factory=dict)   # price -> qty
    asks: Dict[float, float] = field(default_factory=dict)
    last_update_id: int = 0
    cvd: float = 0.0
    # rolling windows (timestamp -> cumulative)
    cvd_series: deque = field(default_factory=lambda: deque(maxlen=300))  # 5min @ 1s
    buy_vol_series: deque = field(default_factory=lambda: deque(maxlen=300))
    sell_vol_series: deque = field(default_factory=lambda: deque(maxlen=300))
    trade_sizes: deque = field(default_factory=lambda: deque(maxlen=500))  # for large trade detection


class OrderFlowEngine:
    """
    Background engine: connects to Binance WS, maintains per-symbol state.
    Thread-safe get_snapshot(symbol) for agents.
    """
    def __init__(self, symbols: List[str]):
        self.symbols = [s.lower().replace('/', '') for s in symbols]
        self.state: Dict[str, SymbolState] = {s: SymbolState() for s in self.symbols}
        self._lock = threading.RLock()
        self._running = False
        self._ws_task = None
        self._loop = None
        self._trade_count = 0
        self._last_prices: Dict[str, float] = {}

    def start(self):
        """Start background asyncio loop in a daemon thread."""
        if self._running:
            return
        self._running = True
        def run_loop():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._run_websocket())
        self._thread = threading.Thread(target=run_loop, daemon=True)
        self._thread.start()
        # wait for connection
        time.sleep(2)

    def stop(self):
        self._running = False
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)

    def get_snapshot(self, symbol: str) -> Optional[OrderFlowSnapshot]:
        """Thread-safe: return current order flow snapshot for symbol."""
        sym = symbol.lower().replace('/', '')
        with self._lock:
            st = self.state.get(sym)
            if not st or not st.trades:
                return None
            return self._compute_snapshot(sym, st)

    def _compute_snapshot(self, sym: str, st: SymbolState) -> OrderFlowSnapshot:
        now = int(time.time() * 1000)
        cutoff_5m = now - 300000
        cutoff_1m = now - 60000
        recent_5m = [t for t in st.trades if t.timestamp > cutoff_5m]
        recent_1m = [t for t in st.trades if t.timestamp > cutoff_1m]
        if not recent_5m:
            recent_5m = list(st.trades)[-100:]
        if not recent_1m:
            recent_1m = list(st.trades)[-20:] if st.trades else recent_5m

        # CVD & aggressive volume
        buy_vol_5m = sum(t.quantity for t in recent_5m if not t.is_buyer_maker)
        sell_vol_5m = sum(t.quantity for t in recent_5m if t.is_buyer_maker)
        cvd_5m = buy_vol_5m - sell_vol_5m
        buy_vol_1m = sum(t.quantity for t in recent_1m if not t.is_buyer_maker)
        sell_vol_1m = sum(t.quantity for t in recent_1m if t.is_buyer_maker)
        cvd_1m = buy_vol_1m - sell_vol_1m
        total_buy = sum(t.quantity for t in st.trades if not t.is_buyer_maker)
        total_sell = sum(t.quantity for t in st.trades if t.is_buyer_maker)
        cvd_total = total_buy - total_sell

        # Large trade detection
        if st.trade_sizes and len(st.trade_sizes) > 10:
            avg_size = sum(st.trade_sizes) / len(st.trade_sizes)
            large_threshold = avg_size * LARGE_TRADE_MULTIPLIER
        else:
            large_threshold = 0.0
        large_trades = [t for t in recent_5m if t.quantity > large_threshold] if large_threshold > 0 else []
        large_buy_vol = sum(t.quantity for t in large_trades if not t.is_buyer_maker)
        large_sell_vol = sum(t.quantity for t in large_trades if t.is_buyer_maker)
        largest = max((t.quantity for t in recent_5m), default=0.0)

        # Iceberg detection
        iceberg = self._detect_iceberg(recent_5m)
        # Iceberg side: buy or sell
        iceberg_side = "none"
        if iceberg and recent_5m:
            last20 = recent_5m[-20:]
            buy_count = sum(1 for t in last20 if not t.is_buyer_maker)
            sell_count = sum(1 for t in last20 if t.is_buyer_maker)
            iceberg_side = "buy" if buy_count > sell_count else "sell"

        # L2 book imbalance: sort bids descending (best first), asks ascending (best first)
        sorted_bids = sorted(st.bids.items(), key=lambda x: -x[0])[:10]
        sorted_asks = sorted(st.asks.items(), key=lambda x: x[0])[:10]
        bid_vol = sum(qty for _, qty in sorted_bids)
        ask_vol = sum(qty for _, qty in sorted_asks)
        imbalance = bid_vol / ask_vol if ask_vol > 0 else 999.0
        imbalance = min(max(imbalance, 0.01), 100.0)  # clamp to reasonable range

        # Spread
        best_bid = sorted_bids[0][0] if sorted_bids else 0.0
        best_ask = sorted_asks[0][0] if sorted_asks else 0.0
        mid = (best_bid + best_ask) / 2 if best_bid and best_ask else 0.0
        spread_bps = ((best_ask - best_bid) / mid * 10000) if mid > 0 else 0.0

        # Flow direction & strength
        total_vol_5m = buy_vol_5m + sell_vol_5m
        if cvd_5m > 0:
            flow_dir = "bullish"
            strength = min(abs(cvd_5m) / (total_vol_5m + 1e-9) * 2, 1.0)
        elif cvd_5m < 0:
            flow_dir = "bearish"
            strength = min(abs(cvd_5m) / (total_vol_5m + 1e-9) * 2, 1.0)
        else:
            flow_dir = "neutral"
            strength = 0.0

        return OrderFlowSnapshot(
            symbol=sym.upper(),
            timestamp=now,
            cvd=cvd_total,
            cvd_5m=cvd_5m,
            cvd_1m=cvd_1m,
            aggressive_buy_vol_5m=buy_vol_5m,
            aggressive_sell_vol_5m=sell_vol_5m,
            large_trades_count_5m=len(large_trades),
            largest_trade_5m=largest,
            iceberg_suspected=iceberg,
            iceberg_side=iceberg_side,
            large_buy_volume_5m=large_buy_vol,
            large_sell_volume_5m=large_sell_vol,
            bid_ask_imbalance=imbalance,
            spread_bps=spread_bps,
            flow_direction=flow_dir,
            flow_strength=strength,
        )

    def _detect_iceberg(self, trades: List[TradeEvent]) -> bool:
        """Simple iceberg heuristic: >=3 trades within 2s at same price, similar size."""
        if len(trades) < 3:
            return False
        # group by price rounded to 4 decimals
        from collections import defaultdict
        buckets = defaultdict(list)
        for t in trades[-20:]:
            key = round(t.price, 4)
            buckets[key].append(t)
        for price, group in buckets.items():
            if len(group) >= 3:
                sizes = [g.quantity for g in group]
                avg = sum(sizes) / len(sizes)
                if all(abs(s - avg) / avg < 0.15 for s in sizes):  # within 15%
                    # check time clustering
                    times = [g.timestamp for g in group]
                    if max(times) - min(times) < 2000:  # within 2 seconds
                        return True
        return False

    # ─── WebSocket Loop ───
    async def _run_websocket(self):
        streams = [f"{s}@depth@100ms" for s in self.symbols] + \
                  [f"{s}@trade" for s in self.symbols]
        url = f"{WS_URL}/{'/'.join(streams)}"
        while self._running:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    async for msg in ws:
                        data = json.loads(msg)
                        self._handle_message(data)
            except Exception as e:
                print(f"[OrderFlowEngine] WS error: {e}, reconnecting in {RECONNECT_DELAY}s...")
                await asyncio.sleep(RECONNECT_DELAY)

    def _handle_message(self, data: dict):
        # Depth update
        if 'b' in data and 'a' in data:  # depth stream
            sym = data.get('s', '').lower()
            with self._lock:
                st = self.state.get(sym)
                if not st:
                    return
                # update bids
                for price_str, qty_str in data['b']:
                    price = float(price_str)
                    qty = float(qty_str)
                    if qty == 0:
                        st.bids.pop(price, None)
                    else:
                        st.bids[price] = qty
                # update asks
                for price_str, qty_str in data['a']:
                    price = float(price_str)
                    qty = float(qty_str)
                    if qty == 0:
                        st.asks.pop(price, None)
                    else:
                        st.asks[price] = qty
        # Trade stream
        elif 'p' in data and 'q' in data:  # trade stream
            sym = data.get('s', '').lower()
            with self._lock:
                st = self.state.get(sym)
                if not st:
                    return
                trade = TradeEvent(
                    timestamp=data['T'],
                    price=float(data['p']),
                    quantity=float(data['q']),
                    is_buyer_maker=data['m'],
                    trade_id=data['t'],
                )
                st.trades.append(trade)
                st.trade_sizes.append(trade.quantity)
                self._trade_count += 1
                self._last_prices[sym] = trade.price
                # update CVD
                if not trade.is_buyer_maker:
                    st.cvd += trade.quantity
                else:
                    st.cvd -= trade.quantity


# ─── Singleton accessor for agents ───
_engine_instance: Optional[OrderFlowEngine] = None
_engine_lock = threading.Lock()

def get_order_flow_engine(symbols: List[str] = None) -> OrderFlowEngine:
    """Get or create the singleton engine. Call with symbols on first use."""
    global _engine_instance
    with _engine_lock:
        if _engine_instance is None:
            if symbols is None:
                # default: top liquid pairs from market scanner
                symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
                          "ADAUSDT", "DOGEUSDT", "MATICUSDT", "AVAXUSDT", "LINKUSDT"]
            _engine_instance = OrderFlowEngine(symbols)
            _engine_instance.start()
        return _engine_instance

def shutdown_order_flow_engine():
    global _engine_instance
    with _engine_lock:
        if _engine_instance:
            _engine_instance.stop()
            _engine_instance = None


# ─── Quick test when run directly ───
if __name__ == "__main__":
    import sys
    symbols = sys.argv[1:] if len(sys.argv) > 1 else ["BTCUSDT", "ETHUSDT"]
    engine = get_order_flow_engine(symbols)
    print(f"Started engine for {symbols}. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(3)
            for s in symbols:
                snap = engine.get_snapshot(s)
                if snap:
                    print(f"{s}: CVD_5m={snap.cvd_5m:.2f}, flow={snap.flow_direction} "
                          f"({snap.flow_strength:.2f}), imb={snap.bid_ask_imbalance:.2f}, "
                          f"spread={snap.spread_bps:.1f}bps, large={snap.large_trades_count_5m}, "
                          f"iceberg={snap.iceberg_suspected}")
    except KeyboardInterrupt:
        shutdown_order_flow_engine()
        print("Stopped.")