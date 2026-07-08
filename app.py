import sys
import os
import json
import webbrowser
import gc
from threading import Timer
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import Flask, jsonify, render_template, request

sys.path.insert(0, os.path.dirname(__file__))

from core.data_fetcher import DataFetcher
from core.trade_manager import TradeManager
from config import SYMBOL, TIMEFRAME

app = Flask(__name__, template_folder="templates", static_folder="static")
trade_mgr = TradeManager()

AI_OVERRIDE = []  # Set by opencode AI via /api/override_ai

# All prices are fetched live from Binance. There is NO simulated/fallback
# price table — if the exchange is unreachable the system reports an error
# instead of showing a fabricated number.

TOP_CRYPTOS = [
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT",
    "XRP/USDT", "ADA/USDT", "DOGE/USDT", "AVAX/USDT",
    "DOT/USDT", "LINK/USDT",
]


def analyze_symbol(symbol, timeframe="15m"):
    try:
        fd = DataFetcher(symbol, timeframe, limit=30)
        df = fd.fetch_ohlcv()
        closes = df["close"].values.astype(float)
        price = float(closes[-1])
        prev = float(closes[0])
        high_30 = float(max(df["high"]))
        low_30 = float(min(df["low"]))
        vol = float(df["volume"].iloc[-1])
        avg_vol = float(df["volume"].mean())
        vol_ratio = round(vol / avg_vol, 1) if avg_vol > 0 else 1
        change_pct = round((price / prev - 1) * 100, 2)

        signal = 0.0
        reasons = []
        direction = "NEUTRAL"

        if change_pct > 1.5:
            signal += 0.3
            reasons.append("strong_up")
        elif change_pct > 0.5:
            signal += 0.15
            reasons.append("up")
        elif change_pct < -1.5:
            signal -= 0.3
            reasons.append("strong_down")
        elif change_pct < -0.5:
            signal -= 0.15
            reasons.append("down")

        if vol_ratio > 2.0:
            signal += 0.2 if change_pct > 0 else -0.2
            reasons.append("high_vol")
        elif vol_ratio > 1.5:
            signal += 0.1 if change_pct > 0 else -0.1
            reasons.append("elevated_vol")

        dist_to_high = ((high_30 - price) / price) * 100
        dist_to_low = ((price - low_30) / price) * 100
        if dist_to_low < 0.5:
            signal += 0.2
            reasons.append("near_support")
            direction = "LONG"
        elif dist_to_high < 0.5:
            signal -= 0.2
            reasons.append("near_resistance")
            direction = "SHORT"
        elif signal > 0.1:
            direction = "LONG"
        elif signal < -0.1:
            direction = "SHORT"

        confidence = min(0.85, max(0.3, abs(signal) * 0.6 + 0.3))
        signal = max(-1, min(1, signal))

        return {
            "symbol": symbol,
            "price": price,
            "signal": round(signal, 4),
            "confidence": round(confidence, 2),
            "direction": direction,
            "change_pct": change_pct,
            "vol_ratio": vol_ratio,
            "reasons": reasons,
            "high_30": high_30,
            "low_30": low_30,
        }
    except Exception as e:
        return {"symbol": symbol, "error": str(e)}


@app.route("/")
def index():
    scores = trade_mgr.agent_scores
    stats = trade_mgr.get_stats()
    return render_template(
        "index.html",
        symbol=SYMBOL,
        timeframe=TIMEFRAME,
        scores=scores,
        stats=stats,
    )


def enrich_ai_rec(rec):
    """Make AI override recommendations compatible with the frontend renderer.
    Uses the timeout-bounded price source so a slow exchange API never blocks
    the (single-threaded) Flask server."""
    symbol = rec.get("symbol")
    direction = rec.get("direction", "NEUTRAL")
    conviction = float(rec.get("conviction", rec.get("confidence", 0.5)))
    price = trade_mgr.price_for(symbol)
    rng = trade_mgr.recent_range(symbol)
    if rng:
        high_30, low_30 = round(rng[0], 4), round(rng[1], 4)
    elif price:
        high_30 = round(price * 1.02, 4)
        low_30 = round(price * 0.98, 4)
    else:
        high_30 = low_30 = None
    signal = round(conviction if direction == "LONG" else -conviction, 4)
    reason = rec.get("reason", "")
    reasons = [r.strip() for r in str(reason).split(",") if r.strip()][:6]
    if not reasons:
        reasons = [direction.lower()]
    enriched = dict(rec)
    enriched.update({
        "price": price,
        "signal": signal,
        "confidence": round(conviction, 2),
        "high_30": high_30,
        "low_30": low_30,
        "reasons": reasons,
    })
    return enriched


@app.route("/api/recommend", methods=["GET"])
def recommend():
    global AI_OVERRIDE
    if AI_OVERRIDE:
        recs = [enrich_ai_rec(r) for r in AI_OVERRIDE]
        return jsonify({
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "recommendations": recs,
            "total_scanned": len(TOP_CRYPTOS),
            "source": "ai",
        })
    results = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(analyze_symbol, sym, TIMEFRAME): sym for sym in TOP_CRYPTOS}
        for f in as_completed(futures):
            r = f.result()
            if "error" not in r:
                results.append(r)
    gc.collect()

    results.sort(key=lambda x: abs(x["signal"]) * x["confidence"], reverse=True)
    top5 = results[:5]

    return jsonify({
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "recommendations": top5,
        "total_scanned": len(results),
        "source": "formula",
    })


def normalize_agents(agents, conviction, direction):
    """Convert agents into a dict {name: {signal, confidence}} for scoring."""
    if isinstance(agents, dict) and agents:
        return agents
    signal = conviction if direction == "LONG" else -conviction
    if isinstance(agents, str) and agents:
        names = [a.strip() for a in agents.split(",") if a.strip()]
    else:
        names = ["AI"]
    return {name: {"signal": signal, "confidence": conviction} for name in names}


@app.route("/api/override_ai", methods=["POST"])
def override_ai():
    global AI_OVERRIDE
    data = request.get_json()
    recs = data.get("recommendations", [])
    default_duration = data.get("duration_seconds", 900)
    for r in recs:
        if "duration_seconds" not in r:
            r["duration_seconds"] = default_duration
        conviction = float(r.get("conviction", r.get("confidence", 0.5)))
        r["agents"] = normalize_agents(r.get("agents"), conviction, r.get("direction", "NEUTRAL"))
    if len(recs) > 5:
        recs = recs[:5]
    AI_OVERRIDE = recs
    return jsonify({"status": "ok", "count": len(recs)})


@app.route("/api/clear_ai", methods=["POST"])
def clear_ai():
    global AI_OVERRIDE
    AI_OVERRIDE = []
    return jsonify({"status": "ok"})


@app.route("/api/execute", methods=["POST"])
def execute_trade():
    data = request.get_json()
    symbol = data.get("symbol")
    direction = data.get("direction")
    entry_price = data.get("entry_price")
    signal = data.get("signal") or 0
    confidence = data.get("confidence") or 0
    agents = data.get("agents", {})
    duration_seconds = data.get("duration_seconds", 900)

    valid_directions = {"LONG", "SHORT"}
    if direction not in valid_directions:
        return jsonify({"status": "error", "message": "Invalid direction"}), 400

    if not entry_price or float(entry_price) <= 0:
        entry_price = trade_mgr.price_for(symbol)
        if not entry_price:
            return jsonify({"status": "error", "message": "Cannot fetch real Binance price for entry — no fallback available"}), 400

    if not agents and AI_OVERRIDE:
        for rec in AI_OVERRIDE:
            if rec.get("symbol") == symbol:
                agents = rec.get("agents", {})
                break

    if not agents:
        source = data.get("source", "formula")
        agents = {
            "AnalystAgent": {
                "signal": signal if direction == "LONG" else -signal,
                "confidence": confidence,
            }
        }

    trade = trade_mgr.create_trade(
        symbol=symbol,
        direction=direction,
        entry_price=entry_price,
        signal=signal,
        confidence=confidence,
        agents=agents,
        duration_seconds=duration_seconds,
    )
    if "error" in trade:
        return jsonify({"status": "error", "message": trade["error"]}), 400
    return jsonify({"status": "ok", "trade": trade})


@app.route("/api/reset_balance", methods=["POST"])
def reset_balance():
    trade_mgr.reset_balance()
    return jsonify({"status": "ok", "balance": trade_mgr.get_balance()})


@app.route("/api/close_trade", methods=["POST"])
def close_trade():
    data = request.get_json()
    trade_id = data.get("trade_id")
    force = data.get("force", False)
    trade = trade_mgr.close_trade(trade_id, force=force)
    if trade is None:
        return jsonify({"status": "error", "message": "Trade not found"}), 404
    if "error" in trade:
        return jsonify({"status": "error", "message": trade["error"]}), 400
    trade_mgr._save_scores()
    return jsonify({"status": "ok", "trade": trade})


@app.route("/api/status", methods=["GET"])
def status():
    closed_ids = trade_mgr._check_expired_trades()
    status_data = trade_mgr.get_status()
    stats = trade_mgr.get_stats()
    return jsonify({
        "status": "ok",
        "active": status_data["active"],
        "history": status_data["history"],
        "stats": stats,
        "balance": status_data.get("balance", {}),
        "scores": status_data.get("scores", {}),
        "just_closed": closed_ids,
    })


@app.route("/api/scores", methods=["GET"])
def scores():
    return jsonify({
        "status": "ok",
        "scores": trade_mgr.agent_scores,
        "stats": trade_mgr.get_stats(),
    })


@app.route("/api/live_prices", methods=["GET"])
def live_prices():
    symbols = request.args.get("symbols", "")
    if not symbols:
        return jsonify({"status": "ok", "prices": {}})
    sym_list = [s.strip() for s in symbols.split(",") if s.strip()]
    prices = {}
    for sym in sym_list:
        anchor = None
        for t in trade_mgr.active_trades.values():
            if t["symbol"] == sym:
                anchor = t["entry_price"]
                break
        prices[sym] = trade_mgr.price_for(sym, anchor)
    return jsonify({"status": "ok", "prices": prices})


@app.route("/api/check_expired", methods=["POST"])
def check_expired():
    trade_mgr._check_expired_trades()
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = 5000
    print(f"\n  Server: http://127.0.0.1:{port}")
    Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(debug=False, host="127.0.0.1", port=port)
