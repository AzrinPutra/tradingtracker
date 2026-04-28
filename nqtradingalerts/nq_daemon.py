#!/usr/bin/env python3
"""
NQ Trading Daemon
Runs on server as systemd service.
Tracks Asia/London/OR levels via yfinance, sends Telegram alerts.
State written to ~/.nq_state.json for CLI consumption.
"""

import json
import time
import logging
import os
import sys
import signal
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

# ── Dependencies ────────────────────────────────────────────────────────────────
try:
    import yfinance as yf
    import requests
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Activate venv: source ~/nqtradingalerts/bin/activate")
    sys.exit(1)

# ── Config ──────────────────────────────────────────────────────────────────────
SGT            = timezone(timedelta(hours=8))
STATE_FILE     = Path.home() / ".nq_state.json"
ENV_FILE       = Path.home() / ".nq_trading.env"
LOG_FILE       = Path.home() / ".nq_daemon.log"
POLL_INTERVAL  = 60       # seconds between price fetches
NQ_SYMBOL      = "NQ=F"
ES_SYMBOL      = "ES=F"
YM_SYMBOL      = "YM=F"
RTY_SYMBOL     = "RTY=F"
ALL_SYMBOLS    = [NQ_SYMBOL, ES_SYMBOL, YM_SYMBOL, RTY_SYMBOL]

# ── Logging ─────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("nq_daemon")

# ── Load env ────────────────────────────────────────────────────────────────────
def load_env() -> dict:
    env = {}
    if not ENV_FILE.exists():
        log.error(f"Env file not found: {ENV_FILE}")
        sys.exit(1)
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    required = ["NQ_TELEGRAM_BOT_TOKEN", "NQ_TELEGRAM_CHAT_ID"]
    for key in required:
        if key not in env:
            log.error(f"Missing required env var: {key}")
            sys.exit(1)
    return env

# ── Telegram ─────────────────────────────────────────────────────────────────────
def send_telegram(token: str, chat_id: str, message: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(url, json={
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "None",
        }, timeout=10)
        if resp.status_code == 200:
            log.info(f"Telegram sent: {message[:60]}...")
            return True
        else:
            log.warning(f"Telegram failed: {resp.status_code} {resp.text[:100]}")
            return False
    except Exception as e:
        log.warning(f"Telegram error: {e}")
        return False

# ── State ────────────────────────────────────────────────────────────────────────
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return default_state()

def default_state() -> dict:
    today = now_sgt().strftime("%Y-%m-%d")
    return {
        "date":               today,
        "current_killzone":   "OFF_HOURS",
        "last_price":         None,
        "last_updated":       None,
        # Asia session
        "asia_high":          None,
        "asia_low":           None,
        "asia_locked":        False,
        "asia_alerted":       False,
        # London session
        "london_high":        None,
        "london_low":         None,
        "london_locked":      False,
        "london_alerted":     False,
        # OR window
        "or_high":            None,
        "or_low":             None,
        "or_width":           None,
        "or_locked":          False,
        "or_valid":           False,
        "or_alerted":         False,
        # Index snapshots
        "es_pct":             None,
        "ym_pct":             None,
        "rty_pct":            None,
        "nq_pct":             None,
        # Alert flags (prevent duplicate sends)
        "alert_asia_open":    False,
        "alert_london_open":  False,
        "alert_ny_premarket": False,
        "alert_orb_open":     False,
        "alert_orb_locked":   False,
        "alert_ny_lunch":     False,
        "alert_session_close":False,
    }

def save_state(state: dict):
    STATE_FILE.write_text(json.dumps(state, indent=2))

def reset_if_new_day(state: dict) -> dict:
    today = now_sgt().strftime("%Y-%m-%d")
    if state.get("date") != today:
        log.info(f"New trading day: {today}. Resetting state.")
        return default_state()
    return state

# ── Time helpers ─────────────────────────────────────────────────────────────────
def now_sgt() -> datetime:
    return datetime.now(SGT)

def sgt_hm() -> tuple:
    n = now_sgt()
    return n.hour, n.minute

def mins_since_midnight() -> int:
    h, m = sgt_hm()
    return h * 60 + m

def in_window(start_h, start_m, end_h, end_m) -> bool:
    now_m = mins_since_midnight()
    start = start_h * 60 + start_m
    end   = end_h   * 60 + end_m
    return start <= now_m < end

def current_killzone() -> str:
    if in_window(8, 0, 10, 0):   return "ASIA"
    if in_window(15, 0, 17, 0):  return "LONDON"
    if in_window(21, 0, 21, 30): return "NY_PREMARKET"
    if in_window(21, 30, 21, 45):return "ORB_WINDOW"
    if in_window(21, 45, 23, 0): return "ENTRY_ZONE"
    if in_window(23, 0, 24, 0):  return "NY_LUNCH"
    if in_window(0, 0, 2, 0):    return "NY_LUNCH"
    if in_window(2, 0, 5, 0):    return "NY_AFTERNOON"
    return "OFF_HOURS"

# ── Price fetch ──────────────────────────────────────────────────────────────────
def fetch_prices() -> Optional[dict]:
    try:
        tickers = yf.download(
            ALL_SYMBOLS,
            period="1d",
            interval="1m",
            group_by="ticker",
            progress=False,
            threads=True,
            auto_adjust=True,
        )
        result = {}
        for sym in ALL_SYMBOLS:
            try:
                df = tickers[sym]
                if df is None or df.empty:
                    result[sym] = None
                    continue
                last_close = float(df["Close"].dropna().iloc[-1])
                first_open = float(df["Open"].dropna().iloc[0])
                high       = float(df["High"].dropna().max())
                low        = float(df["Low"].dropna().min())
                pct        = ((last_close - first_open) / first_open) * 100
                result[sym] = {
                    "price": last_close,
                    "high":  high,
                    "low":   low,
                    "pct":   round(pct, 3),
                    "open":  first_open,
                }
            except Exception as e:
                log.debug(f"Parse error for {sym}: {e}")
                result[sym] = None
        return result
    except Exception as e:
        log.warning(f"Price fetch failed: {e}")
        return None

def fetch_session_range(symbol: str, start_h: int, start_m: int,
                         end_h: int, end_m: int) -> Optional[dict]:
    """
    Fetch the high/low for a specific time window today using 1m bars.
    Returns {"high": float, "low": float} or None.
    """
    try:
        df = yf.download(symbol, period="1d", interval="1m",
                         progress=False, auto_adjust=True)
        if df is None or df.empty:
            return None
        df.index = df.index.tz_convert(SGT)
        start = df.index[0].replace(hour=start_h, minute=start_m, second=0)
        end   = df.index[0].replace(hour=end_h,   minute=end_m,   second=0)
        window = df[(df.index >= start) & (df.index < end)]
        if window.empty:
            return None
        return {
            "high": float(window["High"].max()),
            "low":  float(window["Low"].min()),
        }
    except Exception as e:
        log.debug(f"Session range fetch error: {e}")
        return None

# ── Signal classifier ─────────────────────────────────────────────────────────────
def classify_signal(prices: dict) -> str:
    def pct(sym): 
        d = prices.get(sym)
        return d["pct"] if d else 0.0

    nq  = pct(NQ_SYMBOL)
    es  = pct(ES_SYMBOL)
    ym  = pct(YM_SYMBOL)
    rty = pct(RTY_SYMBOL)

    def up(p, t=0.05):   return p >  t
    def dn(p, t=-0.05):  return p <  t
    def flat(p, t=0.10): return abs(p) < t

    all_up  = all(up(p)  for p in [nq, es, ym, rty])
    all_dn  = all(dn(p)  for p in [nq, es, ym, rty])
    rty_lag = up(nq) and up(es) and up(ym) and rty < nq - 0.15

    if all_up  and nq > 0.3: return "STRONG LONG"
    if all_dn  and nq < -0.3:return "STRONG SHORT"
    if all_up:               return "LONG"
    if all_dn:               return "SHORT"
    if rty_lag:              return "WEAK LONG"
    if up(nq) and flat(es) and dn(rty): return "SKIP — ES/RTY divergence"
    if dn(nq) and up(es):               return "SKIP — ES not confirming short"
    if flat(nq) and flat(es) and flat(ym) and flat(rty): return "FADE"
    return "NEUTRAL"

# ── Alert messages ────────────────────────────────────────────────────────────────
def msg_asia_open() -> str:
    return (
        "ASIA SESSION OPEN (8:00am SGT)\n"
        "Tracking NQ High and Low.\n"
        "Mark Asia H/L on chart.\n"
        "Which side gets swept — buy-side or sell-side?"
    )

def msg_asia_close(high: float, low: float) -> str:
    rng = round(high - low, 1)
    return (
        f"ASIA SESSION CLOSED (10:00am SGT)\n"
        f"Asia High:  {high:.1f}\n"
        f"Asia Low:   {low:.1f}\n"
        f"Asia Range: {rng:.1f} pts\n"
        f"Note which side gets swept during London."
    )

def msg_london_open() -> str:
    return (
        "LONDON KILLZONE OPEN (3:00pm SGT)\n"
        "Tracking NQ High and Low.\n"
        "London sweep of Asia Low = LONG bias for NY.\n"
        "London sweep of Asia High = SHORT bias for NY."
    )

def msg_london_close(high: float, low: float, asia_high: float,
                      asia_low: float) -> str:
    rng = round(high - low, 1)
    if asia_low and high > asia_high:
        bias = "SHORT bias for NY (swept Asia High)"
    elif asia_low and low < asia_low:
        bias = "LONG bias for NY (swept Asia Low)"
    else:
        bias = "NEUTRAL — no clear sweep"
    return (
        f"LONDON KILLZONE CLOSED (5:00pm SGT)\n"
        f"London High:  {high:.1f}\n"
        f"London Low:   {low:.1f}\n"
        f"London Range: {rng:.1f} pts\n"
        f"Bias: {bias}"
    )

def msg_ny_premarket(prices: dict) -> str:
    def fmt(sym, label):
        d = prices.get(sym)
        if not d:
            return f"{label}: N/A"
        arrow = "+" if d["pct"] >= 0 else ""
        return f"{label}: {arrow}{d['pct']:.2f}%"

    signal = classify_signal(prices)
    lines = [
        "NY PRE-MARKET (9:00pm SGT)",
        fmt(NQ_SYMBOL,  "NQ"),
        fmt(ES_SYMBOL,  "ES"),
        fmt(YM_SYMBOL,  "YM"),
        fmt(RTY_SYMBOL, "RTY"),
        f"Signal: {signal}",
        "Set price alerts. Mark prev day H/L.",
    ]
    return "\n".join(lines)

def msg_orb_open() -> str:
    return (
        "ORB WINDOW OPEN (9:30pm SGT)\n"
        "Observing 15m candle.\n"
        "DO NOT ENTER. Define range only.\n"
        "Tracking High and Low until 9:45pm."
    )

def msg_orb_locked(high: float, low: float, prices: dict) -> str:
    width = round(high - low, 1)
    signal = classify_signal(prices) if prices else "UNKNOWN"

    if width < 50:
        verdict = "NO TRADE — OR too narrow (< 50pts)"
    elif width > 200:
        verdict = "NO TRADE — OR too wide (> 200pts)"
    else:
        verdict = f"VALID — trade this OR"

    return (
        f"OR LOCKED (9:45pm SGT)\n"
        f"OR High:  {high:.1f}\n"
        f"OR Low:   {low:.1f}\n"
        f"OR Width: {width:.1f} pts\n"
        f"Signal:   {signal}\n"
        f"Verdict:  {verdict}\n"
        f"Wait for 5m candle CLOSE outside OR."
    )

def msg_ny_lunch() -> str:
    return (
        "NY LUNCH (11:00pm SGT)\n"
        "DEAD ZONE. No new entries.\n"
        "Move open positions to breakeven.\n"
        "Consider early exit."
    )

def msg_session_close() -> str:
    return (
        "NY SESSION CLOSING (5:00am SGT)\n"
        "Close ALL positions now.\n"
        "No exceptions. Hard rule."
    )

# ── Main loop ────────────────────────────────────────────────────────────────────
def main():
    env      = load_env()
    token    = env["NQ_TELEGRAM_BOT_TOKEN"]
    chat_id  = env["NQ_TELEGRAM_CHAT_ID"]
    state    = load_state()

    log.info("NQ Trading Daemon started.")
    send_telegram(token, chat_id,
                  "NQ Trading Daemon online.\nMonitoring killzones and price levels.")

    # Graceful shutdown
    running = True
    def handle_signal(sig, frame):
        nonlocal running
        log.info("Shutdown signal received.")
        running = False
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT,  handle_signal)

    while running:
        try:
            state = reset_if_new_day(state)
            zone  = current_killzone()
            state["current_killzone"] = zone

            # ── Fetch live prices ─────────────────────────────────────────────
            prices = fetch_prices()
            if prices and prices.get(NQ_SYMBOL):
                nq = prices[NQ_SYMBOL]
                state["last_price"]   = nq["price"]
                state["last_updated"] = now_sgt().strftime("%Y-%m-%d %H:%M SGT")
                state["nq_pct"]  = nq["pct"]
                if prices.get(ES_SYMBOL):  state["es_pct"]  = prices[ES_SYMBOL]["pct"]
                if prices.get(YM_SYMBOL):  state["ym_pct"]  = prices[YM_SYMBOL]["pct"]
                if prices.get(RTY_SYMBOL): state["rty_pct"] = prices[RTY_SYMBOL]["pct"]

            # ── ASIA SESSION (8:00–10:00am SGT) ──────────────────────────────
            if zone == "ASIA":
                if not state["alert_asia_open"]:
                    send_telegram(token, chat_id, msg_asia_open())
                    state["alert_asia_open"] = True

                # Update Asia H/L from live 1m bars
                asia_range = fetch_session_range(NQ_SYMBOL, 8, 0, 10, 0)
                if asia_range:
                    state["asia_high"] = round(asia_range["high"], 1)
                    state["asia_low"]  = round(asia_range["low"],  1)
                    log.info(f"Asia range updated: H={state['asia_high']} L={state['asia_low']}")

            # ── Asia close alert ──────────────────────────────────────────────
            if zone not in ("ASIA", "OFF_HOURS") and \
               state["alert_asia_open"] and not state["asia_locked"] and \
               state["asia_high"] and state["asia_low"]:
                send_telegram(token, chat_id,
                              msg_asia_close(state["asia_high"], state["asia_low"]))
                state["asia_locked"] = True
                log.info("Asia session locked.")

            # ── LONDON KILLZONE (3:00–5:00pm SGT) ────────────────────────────
            if zone == "LONDON":
                if not state["alert_london_open"]:
                    send_telegram(token, chat_id, msg_london_open())
                    state["alert_london_open"] = True

                london_range = fetch_session_range(NQ_SYMBOL, 15, 0, 17, 0)
                if london_range:
                    state["london_high"] = round(london_range["high"], 1)
                    state["london_low"]  = round(london_range["low"],  1)
                    log.info(f"London range updated: H={state['london_high']} L={state['london_low']}")

            # ── London close alert ────────────────────────────────────────────
            if zone not in ("ASIA", "LONDON", "OFF_HOURS") and \
               state["alert_london_open"] and not state["london_locked"] and \
               state["london_high"] and state["london_low"]:
                send_telegram(token, chat_id,
                              msg_london_close(
                                  state["london_high"], state["london_low"],
                                  state["asia_high"]   or 0,
                                  state["asia_low"]    or 0,
                              ))
                state["london_locked"] = True
                log.info("London session locked.")

            # ── NY PRE-MARKET (9:00–9:30pm SGT) ──────────────────────────────
            if zone == "NY_PREMARKET" and not state["alert_ny_premarket"]:
                if prices:
                    send_telegram(token, chat_id, msg_ny_premarket(prices))
                    state["alert_ny_premarket"] = True

            # ── ORB WINDOW (9:30–9:45pm SGT) ─────────────────────────────────
            if zone == "ORB_WINDOW":
                if not state["alert_orb_open"]:
                    send_telegram(token, chat_id, msg_orb_open())
                    state["alert_orb_open"] = True

                # Track 15m candle high/low
                orb_range = fetch_session_range(NQ_SYMBOL, 21, 30, 21, 45)
                if orb_range:
                    state["or_high"] = round(orb_range["high"], 1)
                    state["or_low"]  = round(orb_range["low"],  1)
                    state["or_width"] = round(state["or_high"] - state["or_low"], 1)
                    log.info(f"OR updating: H={state['or_high']} L={state['or_low']} W={state['or_width']}")

            # ── OR Lock at 9:45pm ─────────────────────────────────────────────
            if zone == "ENTRY_ZONE" and not state["or_locked"] and \
               state["or_high"] and state["or_low"]:
                width = state["or_width"] or 0
                state["or_valid"]  = 50 <= width <= 200
                state["or_locked"] = True
                send_telegram(token, chat_id,
                              msg_orb_locked(state["or_high"], state["or_low"], prices or {}))
                log.info(f"OR locked: H={state['or_high']} L={state['or_low']} W={width} Valid={state['or_valid']}")

            # ── NY LUNCH warning ──────────────────────────────────────────────
            if zone == "NY_LUNCH" and not state["alert_ny_lunch"]:
                send_telegram(token, chat_id, msg_ny_lunch())
                state["alert_ny_lunch"] = True

            # ── Session close warning ─────────────────────────────────────────
            h, m = sgt_hm()
            if h == 4 and 55 <= m <= 59 and not state["alert_session_close"]:
                send_telegram(token, chat_id, msg_session_close())
                state["alert_session_close"] = True

            save_state(state)
            log.debug(f"Zone: {zone} | NQ: {state.get('last_price')} | "
                      f"OR: {state.get('or_high')}/{state.get('or_low')}")

        except Exception as e:
            log.error(f"Main loop error: {e}", exc_info=True)

        time.sleep(POLL_INTERVAL)

    log.info("NQ Trading Daemon stopped.")
    send_telegram(token, chat_id, "NQ Trading Daemon offline.")

if __name__ == "__main__":
    main()
