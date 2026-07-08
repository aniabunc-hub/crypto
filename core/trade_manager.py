import json
import os
import random
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

TRADES_FILE = Path(__file__).parent.parent / "trades.json"
SCORES_FILE = Path(__file__).parent.parent / "agent_scores.json"
BALANCE_FILE = Path(__file__).parent.parent / "balance.json"

_STARTING_BALANCE = 100.0
_STAKE_PER_TRADE = 10.0


class TradeManager:
    def __init__(self):
        self.active_trades = {}
        self._lock = threading.Lock()
        self._ex = None
        self._last_real = {}
        # Warm the exchange cache in the background so the first price fetch is
        # instant (load_markets for ~4500 symbols otherwise eats the fetch timeout)
        threading.Thread(target=self._get_exchange, daemon=True).start()
        self.trade_history = []
        self.agent_scores = self._load_scores()
        self.starting_balance = _STARTING_BALANCE
        self.cash = _STARTING_BALANCE
        self.stake_per_trade = _STAKE_PER_TRADE
        self._load_balance()
        self._load_trades()
        self._check_expired_trades()

    def _load_balance(self):
        if BALANCE_FILE.exists():
            try:
                with open(BALANCE_FILE) as f:
                    d = json.load(f)
                    self.starting_balance = float(d.get("starting_balance", _STARTING_BALANCE))
                    self.cash = float(d.get("cash", self.starting_balance))
                    self.stake_per_trade = float(d.get("stake_per_trade", _STAKE_PER_TRADE))
            except:
                pass

    def _save_balance(self):
        with open(BALANCE_FILE, "w") as f:
            json.dump({
                "starting_balance": self.starting_balance,
                "cash": self.cash,
                "stake_per_trade": self.stake_per_trade,
            }, f, indent=2)

    def reset_balance(self):
        self.starting_balance = _STARTING_BALANCE
        self.cash = _STARTING_BALANCE
        self.stake_per_trade = _STAKE_PER_TRADE
        self.active_trades = {}
        self._save_balance()
        self._save_trades()

    def _load_scores(self):
        if SCORES_FILE.exists():
            try:
                with open(SCORES_FILE) as f:
                    return json.load(f)
            except:
                pass
        return {
            "NewsAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "TechnicalAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "SentimentAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "VolumeAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "PatternsAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "crypto-trader": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "market-scanner": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "technical-analyst": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "news-sentiment": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "signal-aggregator": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "liquidity-analyst": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
            "AnalystAgent": {"score": 0, "correct": 0, "wrong": 0, "total": 0},
        }

    def _save_scores(self):
        with open(SCORES_FILE, "w") as f:
            json.dump(self.agent_scores, f, indent=2)

    def _load_trades(self):
        if TRADES_FILE.exists():
            try:
                with open(TRADES_FILE) as f:
                    data = json.load(f)
                    self.trade_history = data.get("history", [])
            except:
                pass

    def _save_trades(self):
        with open(TRADES_FILE, "w") as f:
            json.dump({"history": self.trade_history[-200:]}, f, indent=2)

    def _check_expired_trades(self):
        now = datetime.now()
        expired = []
        for tid, trade in list(self.active_trades.items()):
            entry_time = datetime.fromisoformat(trade["entry_time"])
            duration = trade.get("duration_seconds", 900)
            if (now - entry_time).total_seconds() >= duration:
                expired.append(tid)
        closed_ids = []
        for tid in expired:
            result = self.close_trade(tid, force=True)
            if result and "error" not in result:
                closed_ids.append(tid)
        return closed_ids

    def create_trade(self, symbol, direction, entry_price, signal, confidence, agents, duration_seconds=900):
        if self.cash < 0.01:
            return {"error": "Insufficient balance — no free capital to open a new trade"}
        stake = min(self.stake_per_trade, self.cash)
        self.cash = round(self.cash - stake, 2)
        self._save_balance()

        tid = f"trade_{int(time.time())}_{symbol.replace('/', '')}"
        now = datetime.now()
        trade = {
            "id": tid,
            "symbol": symbol,
            "direction": direction,
            "entry_price": entry_price,
            "entry_time": now.isoformat(),
            "close_time": None,
            "exit_price": None,
            "signal": signal,
            "confidence": confidence,
            "agents": agents,
            "status": "ACTIVE",
            "result": None,
            "duration_seconds": duration_seconds,
            "stake": stake,
        }
        self.active_trades[tid] = trade
        self._save_trades()
        return trade

    def close_trade(self, trade_id, force=False):
        with self._lock:
            trade = self.active_trades.get(trade_id)
            if not trade:
                # Already removed — return the closed record WITHOUT re-processing.
                # Prevents duplicate closes / double-counted balance under
                # concurrent status polling (the 100→138.77 bug).
                for t in self.trade_history:
                    if t["id"] == trade_id and t.get("status") == "CLOSED":
                        return t
                return None

            now = datetime.now()
            entry_time = datetime.fromisoformat(trade["entry_time"])
            elapsed = (now - entry_time).total_seconds()
            duration = trade.get("duration_seconds", 900)

            if elapsed < duration and not force:
                return {"error": f"Trade not yet closed. {duration - elapsed:.0f}s remaining"}

            current_price = self._real_price_with_retry(trade["symbol"])
            if current_price is None:
                return {"error": "Cannot fetch real Binance price at close — trade left OPEN (no fallback permitted)"}

            trade["exit_price"] = current_price
            trade["close_time"] = now.isoformat()
            trade["status"] = "CLOSED"

            direction = trade["direction"]
            entry = trade["entry_price"]

            if direction == "LONG":
                trade["result"] = "WIN" if current_price > entry else "LOSS"
            else:
                trade["result"] = "WIN" if current_price < entry else "LOSS"

            pnl_pct = ((current_price / entry) - 1) * 100
            if direction == "SHORT":
                pnl_pct = -pnl_pct
            trade["pnl_pct"] = round(pnl_pct, 2)

            stake = trade.get("stake", self.stake_per_trade)
            pnl_amount = round(stake * pnl_pct / 100, 2)
            trade["pnl_amount"] = pnl_amount
            trade["stake_value"] = round(stake + pnl_amount, 2)

            self.cash = round(self.cash + stake + pnl_amount, 2)
            self._save_balance()

            self._score_agents(trade)

            self.trade_history.append(trade)
            if trade_id in self.active_trades:
                del self.active_trades[trade_id]
            self._save_trades()
            self._save_scores()
            return trade

    def _real_price_with_retry(self, symbol, attempts=3, delay=1.0):
        """Fetch the REAL Binance price, retrying briefly. Returns None only if a
        real price is truly unreachable — never a fabricated/entry price."""
        for _ in range(attempts):
            p = self.price_for(symbol)
            if p:
                return p
            time.sleep(delay)
        return None

    def _get_exchange(self):
        """Cached, markets-loaded Binance exchange (same path the analysers use)."""
        if self._ex is None:
            try:
                import ccxt
                ex = ccxt.binance({"enableRateLimit": True, "timeout": 5000})
                ex.load_markets()
                self._ex = ex
            except Exception:
                self._ex = None
        return self._ex

    def _fetch_price(self, symbol, timeout=4):
        """Fetch live price from Binance with a hard timeout, reusing a single
        cached exchange that has markets loaded. Falls back to DataFetcher."""
        def _get():
            ex = self._get_exchange()
            if ex:
                try:
                    return float(ex.fetch_ticker(symbol)["last"])
                except Exception:
                    pass
            try:
                from core.data_fetcher import DataFetcher
                p = DataFetcher(symbol, "1m").get_current_price()
                return float(p) if p else None
            except Exception:
                return None
        ex = ThreadPoolExecutor(max_workers=1)
        try:
            return ex.submit(_get).result(timeout=timeout)
        except Exception:
            return None
        finally:
            ex.shutdown(wait=False)

    def price_for(self, symbol, entry_price=None):
        """Return a LIVE price fetched from Binance. There is NO simulation path:
        if the real price cannot be retrieved the function returns None, so the
        UI shows 'unavailable' rather than a fabricated number."""
        real = self._fetch_price(symbol, timeout=10)
        if real:
            self._last_real[symbol] = real
            return real
        # Second attempt via DataFetcher (also real Binance data)
        try:
            from core.data_fetcher import DataFetcher
            p = DataFetcher(symbol, "1m").get_current_price()
            if p:
                p = float(p)
                self._last_real[symbol] = p
                return p
        except Exception:
            pass
        return None

    def recent_range(self, symbol, limit=30, timeout=2.5):
        """Return (high, low) of recent candles with a hard timeout.
        Falls back to None on failure so callers can use a price-based band."""
        def _get():
            try:
                from core.data_fetcher import DataFetcher
                df = DataFetcher(symbol, "15m", limit=limit).fetch_ohlcv()
                return float(df["high"].max()), float(df["low"].min())
            except Exception:
                return None
        ex = ThreadPoolExecutor(max_workers=1)
        try:
            return ex.submit(_get).result(timeout=timeout)
        except Exception:
            return None
        finally:
            ex.shutdown(wait=False)

    def get_balance(self):
        staked = 0.0
        for t in self.active_trades.values():
            stake = t.get("stake", 0)
            pnl = t.get("pnl_pct", 0) or 0
            staked += stake * (1 + pnl / 100)
        equity = self.cash + staked
        roi = ((equity - self.starting_balance) / self.starting_balance * 100) if self.starting_balance else 0
        return {
            "starting_balance": round(self.starting_balance, 2),
            "cash": round(self.cash, 2),
            "staked": round(staked, 2),
            "equity": round(equity, 2),
            "roi_pct": round(roi, 2),
            "stake_per_trade": round(self.stake_per_trade, 2),
            "active_count": len(self.active_trades),
        }

    def _score_agents(self, trade):
        result = trade["result"]
        for agent_name, agent_data in trade.get("agents", {}).items():
            signal = agent_data.get("signal", 0)
            agent_score = self.agent_scores.get(agent_name)
            if agent_score is None:
                agent_score = {"score": 0, "correct": 0, "wrong": 0, "total": 0}
                self.agent_scores[agent_name] = agent_score
            agent_score["total"] += 1
            predicted_correctly = False
            if result == "WIN":
                if (trade["direction"] == "LONG" and signal > 0.1) or \
                   (trade["direction"] == "SHORT" and signal < -0.1):
                    predicted_correctly = True
                elif abs(signal) <= 0.1:
                    predicted_correctly = False
                else:
                    predicted_correctly = False
            else:
                if (trade["direction"] == "LONG" and signal < -0.1) or \
                   (trade["direction"] == "SHORT" and signal > 0.1):
                    predicted_correctly = True
                elif abs(signal) <= 0.1:
                    predicted_correctly = True
                else:
                    predicted_correctly = False

            if predicted_correctly:
                agent_score["correct"] += 1
                agent_score["score"] += 1
            else:
                agent_score["wrong"] += 1
                agent_score["score"] -= 1

    def get_status(self):
        now = datetime.now()
        active = []
        for tid, trade in list(self.active_trades.items()):
            entry_time = datetime.fromisoformat(trade["entry_time"])
            elapsed = (now - entry_time).total_seconds()
            duration = trade.get("duration_seconds", 900)
            remaining = max(0, duration - elapsed)
            trade["remaining_seconds"] = int(remaining)
            trade["elapsed_seconds"] = int(elapsed)
            active.append(trade)

        recent = self.trade_history[-20:][::-1]
        return {
            "active": active,
            "history": recent,
            "scores": self.agent_scores,
            "balance": self.get_balance(),
        }

    def get_stats(self):
        total = len(self.trade_history)
        wins = sum(1 for t in self.trade_history if t["result"] == "WIN")
        losses = sum(1 for t in self.trade_history if t["result"] == "LOSS")
        win_rate = (wins / total * 100) if total > 0 else 0
        return {
            "total_trades": total,
            "wins": wins,
            "losses": losses,
            "win_rate": round(win_rate, 1),
        }
