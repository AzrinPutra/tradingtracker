#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║      NAS100 / NQ — FUNDED ACCOUNT ORB TRADING PLAN  v2          ║
║      Strategy 2 · ORB + Kill Zones · SGT UTC+8                  ║
║      $50K Prop · 2→4 MNQ · Scale on Strength                    ║
╚══════════════════════════════════════════════════════════════════╝
"""

import os, sys, json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ─── COLORS ────────────────────────────────────────────────────────────────────
class C:
    RESET  = "\033[0m";  BOLD   = "\033[1m";  DIM    = "\033[2m"
    GREEN  = "\033[92m"; RED    = "\033[91m";  BLUE   = "\033[94m"
    YELLOW = "\033[93m"; PURPLE = "\033[95m";  CYAN   = "\033[96m"
    WHITE  = "\033[97m"; GRAY   = "\033[90m";  ORANGE = "\033[33m"

def clr(text, *codes):
    return "".join(codes) + str(text) + C.RESET

def clear():
    os.system('cls' if os.name == 'nt' else 'clear')

def width():
    try:    return min(os.get_terminal_size().columns, 82)
    except: return 82

def hr(char="─", color=C.GRAY):
    return clr(char * width(), color)

def box_title(title, color=C.GREEN):
    w   = width()
    pad = max(1, (w - len(title) - 4) // 2)
    bar = "═" * w
    mid = "║" + " " * pad + " " + title + " " + " " * max(0, w - pad - len(title) - 4) + "║"
    return clr(bar, color) + "\n" + clr(mid, color) + "\n" + clr(bar, color)

def section(title, color=C.CYAN):
    return "\n" + clr("▸ " + title, C.BOLD, color) + "\n" + clr("─" * (len(title) + 2), color)

def bullet(text, color=C.WHITE, symbol="•"):
    return "  " + clr(symbol, color) + " " + text

def tag(text, color=C.GREEN):
    return clr("[" + text + "]", C.BOLD, color)

# ─── SGT TIME ──────────────────────────────────────────────────────────────────
SGT = timezone(timedelta(hours=8))
def now_sgt():  return datetime.now(SGT)
def sgt_str():  return now_sgt().strftime("%A, %d %b %Y  %H:%M SGT")

# ─── FUNDED ACCOUNT CONFIG ─────────────────────────────────────────────────────
FA = {
    "account":           50_000,
    "daily_loss_max":     1_000,   # hard breach — stop all trading
    "daily_loss_warn":      500,   # warning — consider stopping
    "daily_profit_max":   1_500,   # cap — stop trading after this
    "payout_min_day":       150,   # min $ per day to count toward streak
    "payout_streak":          5,   # consecutive days needed for payout
    "payout_max":         2_000,   # max per payout request
    "base_contracts":         2,   # always start with 2 MNQ
    "max_contracts":          4,   # max after scaling
    "scale_trigger_pts":    110,   # pts gain before adding 2 MNQ
    "max_trades_day":         2,   # max entries per calendar day
    "partial_pct_lo":      0.50,   # partial exit lower bound (50% of move)
    "partial_pct_hi":      0.70,   # partial exit upper bound (70% of move)
    "pts_per_dollar":       2.0,   # MNQ: $2 per point
}

# ─── STORAGE PATHS ─────────────────────────────────────────────────────────────
JOURNAL_DIR    = Path.home() / ".nq_journal"
TRADES_FILE    = JOURNAL_DIR / "trades.json"
PAYOUT_FILE    = JOURNAL_DIR / "payouts.json"
EXPORTS_DIR    = JOURNAL_DIR / "exports"
CHECKLIST_FILE = Path.home() / ".nq_checklist.json"

def journal_init():
    JOURNAL_DIR.mkdir(exist_ok=True)
    EXPORTS_DIR.mkdir(exist_ok=True)
    if not TRADES_FILE.exists():
        TRADES_FILE.write_text(json.dumps({"trades": [], "version": "2.0"}, indent=2))
    if not PAYOUT_FILE.exists():
        PAYOUT_FILE.write_text(json.dumps({"payouts": [], "total_withdrawn": 0}, indent=2))

def journal_load():
    journal_init()
    return json.loads(TRADES_FILE.read_text())

def journal_save(data):
    TRADES_FILE.write_text(json.dumps(data, indent=2))

def payout_load():
    journal_init()
    return json.loads(PAYOUT_FILE.read_text())

def payout_save(data):
    PAYOUT_FILE.write_text(json.dumps(data, indent=2))

def load_checklist():
    if CHECKLIST_FILE.exists():
        try:
            data  = json.loads(CHECKLIST_FILE.read_text())
            today = now_sgt().strftime("%Y-%m-%d")
            if data.get("date", "") != today:
                return {"date": today, "checked": {}}
            return data
        except: pass
    return {"date": now_sgt().strftime("%Y-%m-%d"), "checked": {}}

def save_checklist(data):
    CHECKLIST_FILE.write_text(json.dumps(data))

def journal_next_id(data):
    if not data["trades"]: return "TRD-001"
    last = data["trades"][-1]["id"]
    num  = int(last.split("-")[1]) + 1
    return "TRD-" + str(num).zfill(3)

# ─── BACKWARDS COMPATIBILITY ───────────────────────────────────────────────────
# Old trades (from v1) may lack "session" / "scaled" / "scale_moved_sl_be".
# These helpers normalise a trade dict before grading or display.

def normalise_trade(t):
    """Return a copy of t with v1 → v2 defaults filled in."""
    t = dict(t)
    t.setdefault("session",          "NY_ORB")
    t.setdefault("scaled",           "N")
    t.setdefault("scale_moved_sl_be","N")
    t.setdefault("final_contracts",  t.get("contracts", FA["base_contracts"]))
    # v1 used hit_tp2 / hit_tp3; map to partial_taken if missing
    if "partial_taken" not in t:
        t["partial_taken"] = "Y" if t.get("hit_tp2") == "Y" else "N"
    return t

# ─── DAILY P&L HELPERS ─────────────────────────────────────────────────────────
def get_today_pnl():
    data  = journal_load()
    today = now_sgt().strftime("%Y-%m-%d")
    ts    = [t for t in data["trades"] if t.get("date") == today]
    return sum(t.get("pnl_usd", 0) for t in ts), len(ts)

def daily_limit_status():
    pnl, count = get_today_pnl()
    if pnl <= -FA["daily_loss_max"]:
        return "hard_loss", C.RED,
    if pnl <= -FA["daily_loss_warn"]:
        return "warn", C.YELLOW
    if pnl >= FA["daily_profit_max"]:
        return "profit_cap", C.GREEN
    if count >= FA["max_trades_day"]:
        return "max_trades", C.YELLOW
    return "ok", C.GREEN

def daily_status_msg():
    pnl, count = get_today_pnl()
    s, col = daily_limit_status()
    dl_max  = FA["daily_loss_max"]
    dl_warn = FA["daily_loss_warn"]
    dp_max  = FA["daily_profit_max"]
    mt      = FA["max_trades_day"]
    if s == "hard_loss":
        return col, "HARD STOP — daily loss $" + str(abs(int(pnl))) + " ≥ $" + str(dl_max) + " limit. NO MORE TRADES."
    if s == "warn":
        return col, "WARNING — daily loss $" + str(abs(int(pnl))) + " approaching $" + str(dl_max) + " limit."
    if s == "profit_cap":
        return col, "DAILY TARGET HIT — $" + str(int(pnl)) + " profit. Stop trading for today."
    if s == "max_trades":
        return col, "MAX TRADES (" + str(count) + "/" + str(mt) + "). No more entries today."
    sign = "+" if pnl >= 0 else ""
    return col, "Within limits — P&L: " + sign + "$" + str(abs(int(pnl))) + "  |  Trades: " + str(count) + "/" + str(mt)

# ─── PAYOUT ELIGIBILITY ────────────────────────────────────────────────────────
def check_payout_eligibility():
    data   = journal_load()
    trades = data["trades"]
    if not trades:
        return {"eligible": False, "reason": "No trades logged", "streak": 0,
                "net": 0, "max_payout": 0, "days_map": {}, "sorted_days": [],
                "total_withdrawn": 0, "days_profitable": 0, "days_total": 0}

    days_map = {}
    for t in trades:
        d   = t.get("date", "")
        pnl = t.get("pnl_usd", 0)
        days_map[d] = days_map.get(d, 0) + pnl

    sorted_days = sorted(days_map.keys())
    net = sum(days_map.values())

    streak = 0
    for d in reversed(sorted_days):
        if days_map[d] >= FA["payout_min_day"]:
            streak += 1
        else:
            break

    pout_data        = payout_load()
    total_withdrawn  = pout_data.get("total_withdrawn", 0)
    eligible         = streak >= FA["payout_streak"] and net > 0
    max_payout       = min(max(net - total_withdrawn, 0), FA["payout_max"])

    if streak < FA["payout_streak"]:
        reason = "Need " + str(FA["payout_streak"] - streak) + " more profitable day(s) ≥ $" + str(FA["payout_min_day"]) + "/day"
    elif net <= 0:
        reason = "Net P&L must be > $0 before payout"
    else:
        reason = "ELIGIBLE — up to $" + str(int(max_payout)) + " available"

    return {
        "eligible":         eligible,
        "reason":           reason,
        "streak":           streak,
        "streak_needed":    FA["payout_streak"],
        "net":              net,
        "total_withdrawn":  total_withdrawn,
        "days_profitable":  len([v for v in days_map.values() if v >= FA["payout_min_day"]]),
        "days_total":       len(sorted_days),
        "days_map":         days_map,
        "sorted_days":      sorted_days,
        "max_payout":       max_payout,
    }

# ─── TRADE GRADER ──────────────────────────────────────────────────────────────
def grade_trade(trade):
    t          = normalise_trade(trade)
    score      = 100
    deductions = []
    bonuses    = []

    or_w = t.get("or_width", 0)
    if not (50 <= or_w <= 200):
        score -= 30
        deductions.append("OR width " + str(or_w) + "pts outside 50–200 range (−30)")

    if t.get("entry_type", "CLOSE") == "WICK":
        score -= 20
        deductions.append("Entered on wick, not candle close (−20)")

    if t.get("moved_sl_wider"):
        score -= 25
        deductions.append("Moved SL wider during trade (−25)")

    if t.get("scaled") == "Y" and t.get("scale_moved_sl_be") != "Y":
        score -= 20
        deductions.append("Scaled but did NOT move SL to BE first (−20)")

    if t.get("followed_checklist") == "Y":
        bonuses.append("Pre-trade checklist completed (+5)")
        score += 5

    if t.get("index_aligned") == "Y":
        bonuses.append("All 4 indices aligned (+5)")
        score += 5

    if t.get("partial_taken") == "Y":
        bonuses.append("Partial executed as planned (+5)")
        score += 5

    outcome = t.get("outcome", "")
    if outcome == "BE":
        bonuses.append("Protected capital at breakeven (+5)")
        score += 5
    if outcome == "WIN" and t.get("scaled") == "Y":
        bonuses.append("Scaled winner — excellent execution (+10)")
        score += 10

    score = max(0, min(100, score))
    if   score >= 90: grade = ("A", C.GREEN)
    elif score >= 75: grade = ("B", C.CYAN)
    elif score >= 60: grade = ("C", C.YELLOW)
    elif score >= 40: grade = ("D", C.ORANGE)
    else:             grade = ("F", C.RED)
    return score, grade, deductions, bonuses

# ─── INPUT HELPERS ─────────────────────────────────────────────────────────────
def ask(prompt, default=None, validator=None, color=C.WHITE):
    suffix = (" [" + str(default) + "]") if default is not None else ""
    while True:
        raw = input(clr("  " + prompt + suffix + ": ", color)).strip()
        val = raw if raw else (str(default) if default is not None else "")
        if not val:
            print(clr("  Required field.", C.RED)); continue
        if validator:
            result = validator(val)
            if result is not True:
                print(clr("  " + result, C.RED)); continue
        return val

def vfloat(v):
    try:    float(v); return True
    except: return "Must be a number."

def vchoice(*choices):
    def _v(v):
        if v.upper() in [c.upper() for c in choices]: return True
        return "Must be one of: " + ", ".join(choices)
    return _v

# ─── SESSION TIMELINE DATA ─────────────────────────────────────────────────────
SESSION_TIMELINE = [
    ("8:00–10:00 AM",  "Tokyo / Asia KZ",     "KZ",    C.PURPLE,
     "Mark Asia HIGH + LOW. Watch for sweep. Valid KZ entry if setup forms."),
    ("3:00–5:00 PM",   "London Kill Zone",    "KZ",    C.BLUE,
     "London sweep of Asia Low → LONG bias. Sweep of Asia High → SHORT bias."),
    ("5:00–9:00 PM",   "London→NY Prep",      "PREP",  C.BLUE,
     "Mark London H/L. Set directional bias. No entries — observation only."),
    ("9:00–9:30 PM",   "NY Pre-Market",       "ALERT", C.YELLOW,
     "Check ES, NQ, YM, RTY % change. Mark prev day H/L. Set level alerts."),
    ("9:30–9:45 PM",   "⚡ ORB WINDOW",       "DEFINE",C.GREEN,
     "DEFINE ONLY. Mark 15m HIGH+LOW. DO NOT ENTER. Calc all levels."),
    ("9:45–11:00 PM",  "Entry Zone",          "TRADE", C.GREEN,
     "5m candle CLOSE outside OR. Confirm indices. Enter 2 MNQ. SL immediately."),
    ("11PM–12:00 AM",  "Trade Management",    "MANAGE",C.YELLOW,
     "Manage. Scale +2 MNQ after +110pts. Partial at 50–70%. No new entries."),
    ("12:00–2:00 AM",  "⚠ NY Lunch",         "AVOID", C.RED,
     "DEAD ZONE. No new entries. Move to BE. Consider early exit."),
    ("2:00–5:00 AM",   "NY Afternoon",        "CLOSE", C.PURPLE,
     "Close ALL before 5:00 AM SGT. No overnight unless SL already past BE."),
]

CONFLUENCE_T1 = [
    ("ORB / KZ Candle Close",  "5m candle must CLOSE outside the range — wick only = NO ENTRY."),
    ("Daily Bias Aligned",     "H4/Daily structure confirms direction. HTF trend must agree."),
    ("Asia+London Context",    "Swept Asia/London Low → LONG. Swept High → SHORT."),
]
CONFLUENCE_T2 = [
    ("ES Confirmation",        "ES (S&P 500) moving same direction. Flat ES = skeptical."),
    ("RTY Not Lagging",        "Russell 2000 confirms risk appetite. RTY lagging = weak rally."),
    ("Prev Day H/L",           "Breakout aligns with sweep of prev day high or low."),
    ("VWAP Position",          "Entry side must align with VWAP. Above = bullish flow."),
]
CONFLUENCE_T3 = [
    ("YM Agreement",           "Dow Jones agrees → broad market strength confirmed."),
    ("ATR 200–500 pts",        "Below 200 = too quiet. Above 600 = stay at 2 MNQ."),
    ("OR Width 50–200pts",     "< 50pts = NO TRADE. > 200pts = NO TRADE. Absolute rule."),
    ("No Major News 60min",    "CPI/FOMC/NFP within 60 min of entry = skip or reduce."),
]
SKIP_CONDITIONS = [
    "CPI / FOMC / NFP within 60 min of entry",
    "OR width < 50 pts — NO TRADE (too narrow/choppy)",
    "OR width > 200 pts — NO TRADE (too wide/volatile)",
    "ES moving OPPOSITE to NQ breakout direction",
    "RTY deeply red while NQ trying to rally",
    "Already took 2 trades today (daily max)",
    "Daily loss >= $500 warning / $1,000 hard limit hit",
    "Daily profit target ($1,500) already hit — DONE for today",
    "ORB trigger fires after 11:00 PM SGT",
    "Extreme macro headline in last 30 min",
    "You feel emotional, tired, or rushed",
]
EXECUTION_STEPS = [
    ("PRE-SESSION ANALYSIS", "8:00 AM – 9:00 PM SGT", C.PURPLE, [
        "Mark ASIA HIGH and ASIA LOW on 5m chart",
        "Did Asia sweep buy-side (highs) or sell-side (lows)?",
        "Mark LONDON HIGH and LONDON LOW",
        "London swept Asia High → SHORT bias for NY",
        "London swept Asia Low → LONG bias for NY",
        "Mark PREVIOUS DAY HIGH and PREVIOUS DAY LOW",
        "Check ES, NQ, YM, RTY % change direction",
        "Confirm macro calendar — any news in next 3 hours?",
        "Check daily P&L — within loss/profit limits?",
        "Check trade count — already taken 2 trades?",
    ]),
    ("INDEX ROTATION CHECK", "9:00–9:30 PM SGT", C.BLUE, [
        "Open ES, NQ, YM, RTY side by side — check % change",
        "All 4 aligned = STRONG trend — trust the ORB",
        "NQ pumping but RTY lagging = WEAK — partial 50%, no scale",
        "ES flat while NQ moves = fakeout risk — skip or reduce",
        "All 4 at resistance = fade incoming",
    ]),
    ("ORB WINDOW", "9:30–9:45 PM SGT", C.GREEN, [
        "DO NOT TOUCH chart — observe only",
        "After 9:45: record OR HIGH and OR LOW exactly",
        "OR WIDTH = High minus Low",
        "OR > 200 pts or < 50 pts: NO TRADE — close the tab",
        "Pre-calc partial target (50–70% of expected move)",
        "Pre-calc scale trigger level (+110pts from entry)",
        "Set price alerts on OR High and OR Low",
    ]),
    ("ENTRY TRIGGER", "9:45 PM onwards", C.YELLOW, [
        "LONG: 5m candle CLOSES above OR High → enter on close",
        "SHORT: 5m candle CLOSES below OR Low → enter on close",
        "Wick only = NO ENTRY — must be candle close",
        "Start with 2 MNQ contracts — always",
        "Breakout matches bias? → 2 MNQ standard",
        "Breakout AGAINST bias? → 1 MNQ only, no scale",
        "No trigger by 11:00 PM SGT → NO TRADE today",
        "Set SL IMMEDIATELY after entry",
    ]),
    ("SCALING RULE", "After +110pts in your favour", C.CYAN, [
        "Move SL on all contracts to BREAKEVEN FIRST",
        "Then add 2 MNQ → total 4 MNQ max",
        "Do NOT scale if RTY is lagging",
        "Do NOT scale within 60 min of NY Lunch (12:00 AM SGT)",
        "Do NOT scale in Asian Kill Zone",
        "After scale: partial 2 of 4 at 50–70% of remaining move",
    ]),
    ("STOP LOSS PLACEMENT", "On entry and after scale", C.RED, [
        "LONG trade: SL below OR Low",
        "SHORT trade: SL above OR High",
        "Hard max risk: $1,000 daily — wider SL means skip",
        "NEVER move SL further away once set",
        "After scaling: move ALL SLs to breakeven",
    ]),
]
INDEX_DECISIONS = [
    ("NQ↑ ES↑ YM↑ RTY↑",     "FULL 2 MNQ LONG — scale eligible, trail to 70%",  tag("STRONG LONG",  C.GREEN)),
    ("NQ↓ ES↓ YM↓ RTY↓",     "FULL 2 MNQ SHORT — scale eligible, trail to 70%", tag("STRONG SHORT", C.RED)),
    ("NQ↑ ES↑ YM↑ RTY↗ lag", "LONG 2 MNQ — partial 50%, NO scale, BE fast",      tag("WEAK LONG",    C.YELLOW)),
    ("NQ↑ ES flat RTY↓",      "SKIP — dangerous divergence",                      tag("SKIP",         C.RED)),
    ("NQ↓ OR break, ES↑",     "SKIP short — ES not confirming",                   tag("SKIP",         C.RED)),
    ("All 4 at resistance",   "Fade incoming — reversal KZ / ORB only",            tag("FADE",         C.PURPLE)),
]
KILL_ZONES = [
    {
        "name":    "Asian Kill Zone",
        "time":    "8:00–10:00 AM SGT",
        "color":   C.PURPLE,
        "context": "Lower liquidity. Levels set here are swept later by London/NY.",
        "setup": [
            "Mark Asian session HIGH and LOW after 10:00 AM",
            "Sweep of SELL-SIDE (lows) during Asia → expect LONG in London/NY",
            "Sweep of BUY-SIDE (highs) during Asia → expect SHORT in London/NY",
            "5m candle CLOSE outside range required — same rule as ORB",
            "Size: 2 MNQ — NO scaling in Asian session",
            "Target: previous day high/low or 100% of Asia range",
            "Partial at 50–70% of move — same rule applies",
        ],
    },
    {
        "name":    "London Kill Zone",
        "time":    "3:00–5:00 PM SGT",
        "color":   C.BLUE,
        "context": "High probability. Institutional accumulation begins here.",
        "setup": [
            "Mark Asia HIGH and LOW before London opens",
            "London often sweeps one side of Asia range in first 30 min",
            "Swept Asia LOW → LONG momentum expected into NY open",
            "Swept Asia HIGH → SHORT momentum expected into NY open",
            "Enter on 5m candle CLOSE outside London range after sweep",
            "SL behind the sweep wick (not OR Low/High for KZ entries)",
            "Target: previous day high/low or 100% of London range",
            "Partial at 50–70% of move — same rule",
            "Scale rule applies if +110pts in your favour",
        ],
    },
    {
        "name":    "NY ORB  (Primary Session)",
        "time":    "9:30–11:00 PM SGT",
        "color":   C.GREEN,
        "context": "Highest volume. Most reliable setup. Primary entry window.",
        "setup": [
            "9:30–9:45 PM: Define 15m opening range — observe only",
            "9:45 PM+: Watch for 5m candle CLOSE outside OR",
            "Confirm with ES, RTY, YM all moving same direction",
            "Enter 2 MNQ on candle close — SL immediately",
            "Scale to 4 MNQ after +110pts — move all SL to BE first",
            "Partial close 50–70% at planned target",
            "No entries after 11:00 PM SGT — hard cutoff",
        ],
    },
]
CHECKLIST_SECTIONS = [
    ("ASIA SESSION  (8:00–10:00 AM SGT)", C.PURPLE, [
        "Mark Asia High and Asia Low on chart",
        "Note which side got swept (buy-side or sell-side)",
        "Asia range size noted (points)",
        "Any major Asian news that moved price?",
        "Check daily P&L from yesterday (payout streak tracking)",
    ]),
    ("LONDON SESSION  (3:00–5:00 PM SGT)", C.BLUE, [
        "Mark London High and London Low",
        "London swept Asia High → SHORT bias for NY",
        "London swept Asia Low → LONG bias for NY",
        "London direction confirmed (bull/bear grind)?",
        "Daily + H4 bias checked and noted",
        "Check: already taken 2 trades today?",
    ]),
    ("PRE-NY  (9:00–9:30 PM SGT)", C.YELLOW, [
        "Mark Previous Day High and Previous Day Low",
        "Check ES % change — confirming direction?",
        "Check NQ % change",
        "Check YM % change — blue chips agreeing?",
        "Check RTY % change — risk appetite confirmed?",
        "All 4 indices aligned? (Strong) or diverging? (Weak)",
        "Macro calendar: no high-impact news next 2 hours?",
        "Daily P&L within limits? (loss < $500 warn / $1,000 hard)",
        "Daily profit not already at $1,500 cap?",
        "Mentally clear and ready?",
    ]),
    ("ORB WINDOW  (9:30–9:45 PM SGT)", C.GREEN, [
        "Observing only — no entry during this window",
        "OR High recorded: ______",
        "OR Low recorded:  ______",
        "OR Width calculated: ______",
        "OR width between 50–200 pts? Outside = NO TRADE",
        "Partial target pre-calculated (50–70% of move): ______",
        "Scale trigger level pre-calculated (+110pts): ______",
        "SL level pre-calculated: ______",
        "Position size: 2 MNQ base (4 MNQ max after scale)",
    ]),
    ("ENTRY TRIGGER  (9:45 PM+)", C.YELLOW, [
        "5m candle CLOSED outside OR? (not just wick)",
        "Breakout direction matches bias?",
        "ES confirming the move?",
        "RTY not lagging (if going long)?",
        "Entered at candle close — 2 MNQ",
        "SL set IMMEDIATELY after entry",
        "Partial target alert set (50–70% of move)",
        "Scale trigger alert set (+110pts)",
        "This is trade #____ of 2 max today",
    ]),
]

# ─── TICKERS ───────────────────────────────────────────────────────────────────
TICKERS = [
    ("NQ=F",  "NQ",  "Nasdaq 100",   "THE FAKEOUT ARTIST", C.YELLOW),
    ("ES=F",  "ES",  "S&P 500",      "THE BOSS",           C.BLUE),
    ("YM=F",  "YM",  "Dow Jones",    "THE BLUE CHIP VOTE", C.PURPLE),
    ("RTY=F", "RTY", "Russell 2000", "THE SNITCH",         C.RED),
]

def fetch_live_quotes():
    try:
        import yfinance as yf
        symbols = [t[0] for t in TICKERS]
        data = yf.download(symbols, period="1d", interval="1m",
                           group_by="ticker", progress=False, threads=True)
        quotes = {}
        for sym, short, *_ in TICKERS:
            try:
                df   = data[sym]["Close"].dropna()
                prev = float(data[sym]["Open"].dropna().iloc[0])
                last = float(df.iloc[-1])
                quotes[short] = {"price": last, "pct": (last - prev) / prev * 100}
            except:
                quotes[short] = None
        return quotes
    except ImportError: return "NO_YFINANCE"
    except:             return None

def pct_arrow(pct):
    if pct is None: return clr("  N/A  ", C.GRAY)
    arrow = "▲" if pct >= 0 else "▼"
    return clr(arrow + " " + ("+" if pct>=0 else "") + str(round(pct,2)) + "%", C.GREEN if pct >= 0 else C.RED, C.BOLD)

def pct_bar(pct, w=20):
    if pct is None: return clr("─" * w, C.GRAY)
    filled = min(w, int(abs(pct) / 2.0 * w))
    return clr("█" * filled, C.GREEN if pct >= 0 else C.RED) + clr("░" * (w - filled), C.GRAY)

def classify_signal(quotes):
    if not quotes or quotes == "NO_YFINANCE": return None, None, None
    def p(d): return (d or {}).get("pct", 0)
    def up(d):   return p(d) >  0.05
    def dn(d):   return p(d) < -0.05
    def flat(d): return abs(p(d)) < 0.10
    nq = quotes.get("NQ"); es = quotes.get("ES")
    ym = quotes.get("YM"); rty= quotes.get("RTY")
    nq_p=p(nq); es_p=p(es); ym_p=p(ym); rty_p=p(rty)
    all_up = all(up(x) for x in [nq,es,ym,rty])
    all_dn = all(dn(x) for x in [nq,es,ym,rty])
    sc_pts = FA["scale_trigger_pts"]
    if all_up  and nq_p > 0.3:  return "STRONG LONG",   C.GREEN,  "All 4 up. 2 MNQ — scale eligible at +" + str(sc_pts) + "pts."
    if all_dn  and nq_p < -0.3: return "STRONG SHORT",  C.RED,    "All 4 down. 2 MNQ — scale eligible at −" + str(sc_pts) + "pts."
    if all_up:                   return "LONG",          C.GREEN,  "All 4 green. 2 MNQ long, standard management."
    if all_dn:                   return "SHORT",         C.RED,    "All 4 red. 2 MNQ short, standard management."
    rty_lag = up(nq) and up(es) and up(ym) and rty_p < nq_p - 0.15
    if rty_lag:                  return "WEAK LONG",     C.YELLOW, "RTY lagging. Partial 50% only — NO SCALE."
    if up(nq) and flat(es) and dn(rty): return "SKIP",  C.RED,    "NQ up but ES flat and RTY down — divergence."
    if dn(nq) and up(es):        return "SKIP SHORT",   C.RED,    "NQ down but ES still up — skip short."
    if all(abs(p(x)) < 0.05 for x in [nq,es,ym,rty]): return "FADE", C.PURPLE, "All flat — watch for reversal KZ."
    if up(nq) and not up(es):    return "CAUTION LONG", C.YELLOW, "NQ up but ES not confirming. 1 MNQ only."
    if dn(nq) and not dn(es):    return "CAUTION SHORT",C.YELLOW, "NQ down but ES not confirming. 1 MNQ only."
    return "NEUTRAL", C.GRAY, "Mixed signals. Wait for clearer alignment."

# ══════════════════════════════════════════════════════════════════════════════
# MENU FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def show_daily_dashboard():
    clear()
    print(box_title("DAILY TRADING DASHBOARD", C.CYAN))
    print(clr("\n  " + sgt_str() + "\n", C.GRAY))

    today        = now_sgt().strftime("%Y-%m-%d")
    pnl, n_trades= get_today_pnl()
    scol, smsg   = daily_status_msg()
    info         = check_payout_eligibility()

    # P&L gauge
    gauge_w = 30
    if pnl < 0:
        fill  = int(min(abs(pnl) / FA["daily_loss_max"], 1.0) * gauge_w)
        gauge = clr("█" * fill, C.RED) + clr("░" * (gauge_w - fill), C.GRAY)
        lbl   = "Loss: $" + str(abs(int(pnl))) + " / $" + str(FA["daily_loss_max"])
    else:
        fill  = int(min(pnl / FA["daily_profit_max"], 1.0) * gauge_w)
        gauge = clr("█" * fill, C.GREEN) + clr("░" * (gauge_w - fill), C.GRAY)
        lbl   = "Profit: $" + str(int(pnl)) + " / $" + str(FA["daily_profit_max"])
    print("  P&L today:    " + gauge + "  " + clr(lbl, scol))
    print("  Status:       " + clr(smsg, scol, C.BOLD))
    print()

    # Trade count bar
    mt        = FA["max_trades_day"]
    t_fill    = int(n_trades / mt * 10)
    t_bar     = clr("█" * t_fill, C.YELLOW) + clr("░" * (10 - t_fill), C.GRAY)
    print("  Trades today: " + t_bar + "  " + clr(str(n_trades) + " / " + str(mt) + " max", C.WHITE))

    # Payout streak bar
    streak     = info["streak"]
    ps         = FA["payout_streak"]
    s_fill     = int(streak / ps * 20)
    s_bar      = clr("█" * s_fill, C.GREEN) + clr("░" * (20 - s_fill), C.GRAY)
    s_col      = C.GREEN if streak >= ps else C.YELLOW
    print("  Payout streak:" + s_bar + "  " + clr(str(streak) + "/" + str(ps) + " days", s_col))

    net     = info["net"]
    net_s   = ("+" if net >= 0 else "") + "$" + str(abs(int(net)))
    net_col = C.GREEN if net > 0 else C.RED
    print("  Net P&L:      " + clr(net_s, net_col, C.BOLD))
    print()

    # Today's trades
    data = journal_load()
    today_trades = [t for t in data["trades"] if t.get("date") == today]
    print(section("TODAY'S TRADES", C.GREEN))
    if not today_trades:
        print(clr("  No trades logged today.\n", C.GRAY))
    else:
        w = width()
        print("  " + clr("─" * w, C.GRAY))
        for t in today_trades:
            nt   = normalise_trade(t)
            tpnl = nt.get("pnl_usd", 0)
            sign = "+" if tpnl >= 0 else ""
            col  = C.GREEN if nt.get("outcome") == "WIN" else C.RED if nt.get("outcome") == "LOSS" else C.YELLOW
            sc, (lt, gcol), _, _ = grade_trade(nt)
            dcol = C.GREEN if nt.get("direction") == "LONG" else C.RED
            sess = {"ASIAN_KZ": "Asia", "LONDON_KZ": "London", "NY_ORB": "ORB"}.get(nt.get("session", "NY_ORB"), "ORB")
            sc_s = clr("SC", C.CYAN) if nt.get("scaled") == "Y" else "  "
            print("  " + clr(nt["id"], C.WHITE) + "  "
                  + clr(nt.get("entry_time", "—"), C.GRAY) + "  "
                  + clr(sess, C.PURPLE) + "  "
                  + clr(nt.get("direction", "—")[:5], dcol) + "  "
                  + "OR:" + clr(str(nt.get("or_width", "—")) + "pts", C.YELLOW) + "  "
                  + sc_s + "  "
                  + clr(nt.get("outcome", "—"), col) + "  "
                  + clr(sign + "$" + str(abs(int(tpnl))), col, C.BOLD) + "  "
                  + clr("Grade:" + lt + "(" + str(sc) + ")", gcol))
        print("  " + clr("─" * w, C.GRAY))
        sign = "+" if pnl >= 0 else ""
        print("  " + clr("Day total:", C.GRAY) + " " + clr(sign + "$" + str(abs(int(pnl))), C.GREEN if pnl >= 0 else C.RED, C.BOLD))

    # Limits reference
    print(section("LIMITS REFERENCE", C.YELLOW))
    limits = [
        ("Daily loss WARNING",    "$" + str(FA["daily_loss_warn"]),  "Reduce or stop"),
        ("Daily loss HARD STOP",  "$" + str(FA["daily_loss_max"]),   "Close all. Done."),
        ("Daily profit cap",      "$" + str(FA["daily_profit_max"]), "Stop trading."),
        ("Max trades / day",      str(FA["max_trades_day"]),         "No exceptions."),
        ("Base contracts",        str(FA["base_contracts"]) + " MNQ","Always start here"),
        ("Max after scale",       str(FA["max_contracts"]) + " MNQ", "After +110pts + BE SL"),
    ]
    for rule, val, note in limits:
        print("  " + clr(rule.ljust(24), C.GRAY) + " " + clr(val.ljust(12), C.WHITE, C.BOLD) + " " + clr(note, C.GRAY))
    print()
    input(clr("  Press Enter to return...", C.GRAY))

def show_sessions():
    clear()
    print(box_title("SESSION TIMELINE — SGT UTC+8", C.BLUE))
    print(clr("\n  " + sgt_str() + "\n", C.GRAY))
    now = now_sgt()
    nm  = now.hour * 60 + now.minute

    def t2m(s):
        t = s.split("–")[0].strip()
        pm = "PM" in t; am = "AM" in t
        t  = t.replace("AM","").replace("PM","").strip()
        p  = t.split(":")
        hh = int(p[0]); mm = int(p[1]) if len(p)>1 else 0
        if pm and hh != 12: hh += 12
        return hh * 60 + mm

    status_map = {
        "KZ":    clr("  ⚡ KZ   ", C.PURPLE, C.BOLD),
        "PREP":  clr(" PREPARE  ", C.BLUE),
        "ALERT": clr("  ALERT   ", C.YELLOW),
        "DEFINE":clr(" ⚡ DEFINE ", C.GREEN, C.BOLD),
        "TRADE": clr("  TRADE   ", C.GREEN),
        "MANAGE":clr(" MANAGE   ", C.YELLOW),
        "AVOID": clr(" ⚠ AVOID  ", C.RED),
        "CLOSE": clr("  CLOSE   ", C.PURPLE),
    }
    for time_str, label, status, color, action in SESSION_TIMELINE:
        is_now = abs(nm - t2m(time_str)) < 90
        now_m  = clr(" ◄ NOW", C.GREEN, C.BOLD) if is_now else ""
        print("  " + clr(time_str.ljust(16), C.WHITE, C.BOLD)
              + " " + status_map.get(status, status)
              + " " + clr(label.ljust(20), color) + now_m)
        print("  " + " " * 16 + "  " + clr(action, C.GRAY) + "\n")
    input(clr("  Press Enter to return...", C.GRAY))

def show_kill_zones():
    clear()
    print(box_title("KILL ZONE ENTRY GUIDE", C.PURPLE))
    print(clr("\n  " + sgt_str() + "\n", C.GRAY))
    for kz in KILL_ZONES:
        print("  " + clr("━" * width(), kz["color"]))
        print("  " + clr(kz["name"], kz["color"], C.BOLD) + "  " + clr(kz["time"], C.GRAY))
        print("  " + clr(kz["context"], C.GRAY) + "\n")
        for step in kz["setup"]:
            print(bullet(step, C.WHITE))
        print()
    print(section("KZ vs ORB — KEY DIFFERENCES", C.CYAN))
    diffs = [
        ("Stop Loss",    "KZ: Behind the sweep wick",    "ORB: Below OR Low / Above OR High"),
        ("Time",         "KZ: 8AM–10AM or 3PM–5PM",      "ORB: 9:45PM–11:00PM only"),
        ("Scaling",      "KZ: No scale in Asian KZ",      "ORB: Scale after +110pts"),
        ("Entry",        "KZ: Sweep + 5m close required", "ORB: 5m close outside range"),
        ("Size",         "KZ: 2 MNQ (no scale Asia)",     "ORB: 2 → 4 MNQ after scale"),
    ]
    for m, kv, ov in diffs:
        print("  " + clr(m.ljust(14), C.GRAY) + " " + clr(kv.ljust(36), C.PURPLE) + " " + clr(ov, C.GREEN))
    print()
    input(clr("  Press Enter to return...", C.GRAY))

def show_confluence():
    clear()
    print(box_title("CONFLUENCE FRAMEWORK", C.GREEN))
    print(section("TIER 1 — MANDATORY  (all 3 required)", C.GREEN))
    for name, desc in CONFLUENCE_T1:
        print("  " + clr("◆", C.GREEN) + " " + clr(name, C.WHITE, C.BOLD))
        print("    " + clr(desc, C.GRAY) + "\n")
    print(section("TIER 2 — STRONG CONFLUENCE  (need 2+ of 4)", C.BLUE))
    for name, desc in CONFLUENCE_T2:
        print("  " + clr("◆", C.BLUE) + " " + clr(name, C.WHITE, C.BOLD))
        print("    " + clr(desc, C.GRAY) + "\n")
    print(section("TIER 3 — BONUS  (any adds confidence)", C.YELLOW))
    for name, desc in CONFLUENCE_T3:
        print("  " + clr("◇", C.YELLOW) + " " + clr(name, C.WHITE, C.BOLD))
        print("    " + clr(desc, C.GRAY) + "\n")
    print(section("SKIP TRADE IF ANY OF THESE PRESENT", C.RED))
    for cond in SKIP_CONDITIONS:
        print(bullet(cond, C.RED, "✗"))
    print()
    input(clr("\n  Press Enter to return...", C.GRAY))

def show_execution():
    clear()
    print(box_title("STEP-BY-STEP EXECUTION", C.CYAN))
    for i, (step, time_str, color, rules) in enumerate(EXECUTION_STEPS, 1):
        print("\n  " + clr("[ STEP " + str(i).zfill(2) + " ]", C.BOLD, color) + " " + clr(step, C.WHITE, C.BOLD))
        print("  " + clr("⏰ " + time_str, C.GRAY))
        print("  " + clr("─" * 50, color))
        for r in rules:
            print(bullet(r, C.GRAY))
        print()
    input(clr("  Press Enter to return...", C.GRAY))

def show_indices():
    clear()
    print(box_title("INDEX ROTATION — LIVE DATA", C.CYAN))
    print(clr("  " + sgt_str() + "\n", C.GRAY))
    print(clr("  Fetching live quotes...", C.GRAY), end="", flush=True)
    quotes = fetch_live_quotes()
    print("\r" + " " * 40 + "\r", end="")
    w = width()
    live_ok = True
    if quotes == "NO_YFINANCE":
        print(clr("  ⚠  yfinance not installed.  Run: pip install yfinance\n", C.YELLOW))
        live_ok = False
    elif quotes is None:
        print(clr("  ⚠  Could not fetch live data (no internet / market closed).\n", C.RED))
        live_ok = False

    if live_ok:
        print(section("LIVE SCOREBOARD", C.GREEN))
        print("  " + "INDEX".ljust(8) + "NAME".ljust(16) + "PRICE".ljust(12) + "CHANGE".ljust(16) + "MAGNITUDE".ljust(22) + "ROLE")
        print("  " + clr("─" * (w-2), C.GRAY))
        roles_map = {"NQ":("THE FAKEOUT ARTIST",C.YELLOW),"ES":("THE BOSS",C.BLUE),
                     "YM":("THE BLUE CHIP VOTE",C.PURPLE),"RTY":("THE SNITCH",C.RED)}
        for sym, short, name, role, rcol in TICKERS:
            q = quotes.get(short)
            price_s = ("$" + str(round(q["price"],1))) if q else clr("N/A", C.GRAY)
            pct_s   = pct_arrow(q["pct"] if q else None)
            bar_s   = pct_bar(q["pct"] if q else None)
            role_lbl, role_col = roles_map[short]
            print("  " + clr(short.ljust(8), C.WHITE, C.BOLD)
                  + clr(name.ljust(16), C.GRAY)
                  + price_s.ljust(12) + "  " + pct_s + "  " + bar_s + "  " + clr(role_lbl, role_col))
        print()
        signal, sig_col, detail = classify_signal(quotes)
        print("  " + clr("─" * (w-2), C.GRAY))
        print("  AUTO SIGNAL  →  ", end="")
        if signal:
            print(clr("[ " + signal + " ]", C.BOLD, sig_col))
            print("  " + clr(detail, sig_col))
        else:
            print(clr("[ UNKNOWN ]", C.GRAY))

        nq_q  = quotes.get("NQ") or {}; es_q = quotes.get("ES") or {}
        rty_q = quotes.get("RTY") or {}
        nq_p  = nq_q.get("pct", 0); es_p = es_q.get("pct", 0); rty_p = rty_q.get("pct", 0)
        print()
        if signal in ("STRONG LONG", "LONG"):
            print("  " + clr("Scale eligible: add 2 MNQ after +" + str(FA["scale_trigger_pts"]) + "pts — move SL to BE first", C.CYAN))
        if signal == "WEAK LONG" or (nq_p > 0 and rty_p < nq_p - 0.2):
            print("  " + clr("RTY lagging — NO SCALE today. Partial 50% only.", C.RED, C.BOLD))
        alerts = []
        if abs(nq_p - es_p) > 0.3:
            alerts.append("⚡ NQ/ES divergence " + str(round(nq_p,2)) + "% vs " + str(round(es_p,2)) + "% — high fakeout risk")
        if nq_p > 0.1 and rty_p < -0.1:
            alerts.append("⚡ RTY NEGATIVE while NQ positive — DO NOT long NQ")
        if abs(nq_p) > 1.5:
            alerts.append("⚡ EXTREME NQ move (" + str(round(nq_p,2)) + "%) — keep 2 MNQ max, no scale")
        if alerts:
            print()
            for a in alerts: print("  " + clr(a, C.RED))
        print()

    print(section("INDEX ROLES", C.CYAN))
    roles_ref = [
        ("ES — S&P 500",  "THE BOSS",           C.BLUE,   "If ES ain't confirming, be skeptical."),
        ("RTY — Russell", "THE SNITCH",          C.RED,    "RTY lagging = weak rally. No scale."),
        ("NQ — Nasdaq",   "THE FAKEOUT ARTIST",  C.YELLOW, "Big moves but fakes without ES+RTY backing."),
        ("YM — Dow",      "THE BLUE CHIP VOTE",  C.PURPLE, "YM agreement = broad strength."),
    ]
    for name, role, color, desc in roles_ref:
        print("  " + clr(name.ljust(18), C.WHITE, C.BOLD) + " " + clr(role, color))
        print("  " + clr(desc, C.GRAY) + "\n")
    print(section("QUICK DECISION TABLE", C.BLUE))
    for scenario, action, sig in INDEX_DECISIONS:
        print("  " + clr(scenario.ljust(26), C.WHITE) + " " + sig + "  " + clr(action, C.GRAY))
    print()
    print(clr("  Data via yfinance · " + sgt_str(), C.GRAY))
    input(clr("\n  Press Enter to return...", C.GRAY))

def show_exit_comparison():
    clear()
    print(box_title("EXIT STRATEGY COMPARISON", C.YELLOW))
    print(clr("\n  Funded account: 2 MNQ base, partial at 50% or 70% of OR width.\n", C.GRAY))
    rows = [
        ("Win Rate",      "74.56%",                           "74.56%"),
        ("Avg Winner",    "+$180 (150pt OR, 2 MNQ)",          "+$220 (150pt OR, 2 MNQ)"),
        ("Avg Loser",     "−$300 (150pt OR, 2 MNQ)",          "−$300 (150pt OR, 2 MNQ)"),
        ("EV / trade",    "+$121",                             "+$140"),
        ("Profit Factor", "2.1",                               "2.3"),
        ("Best For",      "All valid OR days",                 "Strong trend / STRONG LONG days"),
        ("Scale rule",    "2 of 4 contracts at 50%",           "2 of 4 contracts at 70%"),
    ]
    print("  " + clr("METRIC".ljust(18), C.GRAY)
          + clr("PARTIAL 50%".ljust(32), C.BLUE)
          + clr("PARTIAL 70%", C.YELLOW))
    print("  " + clr("─" * 70, C.GRAY))
    for m, v1, v2 in rows:
        print("  " + clr(m.ljust(18), C.GRAY) + clr(v1.ljust(32), C.BLUE) + clr(v2, C.YELLOW))
    print(clr("""
  ┌─────────────────────────────────────────────────────────┐
  │  VERDICT                                                 │
  │  STRONG LONG / STRONG SHORT signal?  → Partial at 70%   │
  │  WEAK LONG / mixed signal?           → Partial at 50%   │
  │  RTY lagging?                        → Partial at 50%   │
  │  < 6 months experience?              → Always 50%       │
  │  Scale triggered (+110pts)?          → Partial 2 of 4   │
  └─────────────────────────────────────────────────────────┘
""", C.CYAN))
    input(clr("  Press Enter to return...", C.GRAY))

def _calc_shared_levels(entry_px, or_width, sl_px, direction, allow_scale):
    """Compute all level/risk numbers shared between ORB and KZ calculators."""
    p   = FA["pts_per_dollar"]
    wr  = 0.7456
    col = C.GREEN if direction == "LONG" else C.RED
    sgn = "+" if direction == "LONG" else "−"

    if direction == "LONG":
        p50     = entry_px + or_width * 0.50
        p70     = entry_px + or_width * 0.70
        tp_full = entry_px + or_width
        sc_trig = entry_px + FA["scale_trigger_pts"]
    else:
        p50     = entry_px - or_width * 0.50
        p70     = entry_px - or_width * 0.70
        tp_full = entry_px - or_width
        sc_trig = entry_px - FA["scale_trigger_pts"]

    sl_dist = abs(entry_px - sl_px)
    risk_2c = sl_dist * p * 2
    p50_win = or_width * 0.50 * p * 1
    p70_win = or_width * 0.70 * p * 1
    run_win = or_width * p * 1
    ev_50   = wr * (p50_win + run_win) - (1 - wr) * risk_2c
    ev_70   = wr * (p70_win + run_win) - (1 - wr) * risk_2c
    risk_pct= risk_2c / FA["account"] * 100
    warn_x  = FA["daily_loss_warn"] / risk_2c if risk_2c else 0
    hard_x  = FA["daily_loss_max"]  / risk_2c if risk_2c else 0

    print(section("EXIT LEVELS  (2 MNQ Base)", C.GREEN))
    print("  Partial 50%: " + clr(str(round(p50,1)), col)
          + "  (" + sgn + str(int(or_width*0.5)) + "pts)  " + clr("← Close 1 MNQ here", C.GRAY))
    print("  Partial 70%: " + clr(str(round(p70,1)), col)
          + "  (" + sgn + str(int(or_width*0.7)) + "pts)  " + clr("← Alternative partial", C.GRAY))
    print("  Full Target: " + clr(str(round(tp_full,1)), col)
          + "  (" + sgn + str(int(or_width)) + "pts)  "   + clr("← 100% range (runner)", C.GRAY))

    if allow_scale:
        print(section("SCALE TRIGGER  (+" + str(FA["scale_trigger_pts"]) + "pts)", C.CYAN))
        print("  Scale level: " + clr(str(round(sc_trig,1)), C.CYAN, C.BOLD))
        print("  Action:      " + clr("Move ALL SL to BE → add 2 MNQ → total 4 MNQ", C.CYAN))
        print("  After scale: " + clr("Partial 2 of 4 at 50–70% of remaining move", C.GRAY))
    else:
        print(section("SCALE RULE", C.RED))
        print("  " + clr("NO SCALING in Asian Kill Zone — 2 MNQ hard cap", C.RED, C.BOLD))

    print(section("RISK ANALYSIS  (Base = 2 MNQ)", C.PURPLE))
    print("  SL distance:        " + clr(str(round(sl_dist,1)) + "pts", C.YELLOW))
    print("  2 MNQ full stop:    " + clr("−$" + str(int(risk_2c)) + "  (" + str(round(risk_pct,2)) + "% account)", C.RED))
    print("  $500 warn at:       " + clr(str(round(warn_x,1)) + "x SL hits", C.YELLOW))
    print("  $1,000 hard stop at:" + clr(str(round(hard_x,1)) + "x SL hits", C.RED))

    print(section("EXPECTED VALUE", C.BLUE))
    ev50_s = ("+" if ev_50>=0 else "") + "$" + str(round(ev_50,2))
    ev70_s = ("+" if ev_70>=0 else "") + "$" + str(round(ev_70,2))
    print("  Partial 50% + runner:  EV = " + clr(ev50_s, C.GREEN if ev_50>0 else C.RED))
    print("  Partial 70% + runner:  EV = " + clr(ev70_s, C.GREEN if ev_70>0 else C.RED))
    dp = FA["daily_profit_max"]
    if ev_50 > 0:
        print("  Trades to $" + str(dp) + " cap:   ~" + clr(str(round(dp/ev_50,1)) + " trades avg", C.CYAN))

def _calc_orb():
    """ORB calculator: range defined by 15m candle, SL = opposite side of OR."""
    print(section("OPENING RANGE LEVELS", C.GREEN))
    try:
        or_high = float(input(clr("  OR High (top of 15m candle): ", C.WHITE)))
        or_low  = float(input(clr("  OR Low  (bottom of 15m candle): ", C.WHITE)))
        raw_dir = input(clr("  Direction (L=Long / S=Short): ", C.WHITE)).strip().upper()
    except (ValueError, EOFError):
        print(clr("\n  Invalid input.", C.RED)); input("\n  Press Enter..."); return

    direction = "LONG" if raw_dir.startswith("L") else "SHORT"
    or_width  = round(or_high - or_low, 1)
    entry_px  = or_high if direction == "LONG" else or_low
    sl_px     = or_low  if direction == "LONG" else or_high

    # OR width validity check
    if or_width < 50:
        print("  " + clr("✗ NO TRADE — OR too narrow (" + str(or_width) + "pts < 50)", C.RED, C.BOLD))
        input(clr("\n  Press Enter...", C.GRAY)); return
    elif or_width > 200:
        print("  " + clr("✗ NO TRADE — OR too wide (" + str(or_width) + "pts > 200)", C.RED, C.BOLD))
        input(clr("\n  Press Enter...", C.GRAY)); return
    else:
        or_warn = clr("✓ VALID  (" + str(or_width) + "pts)", C.GREEN, C.BOLD)

    col  = C.GREEN if direction == "LONG" else C.RED
    sgn  = "+" if direction == "LONG" else "−"

    print(section("ORB LEVELS  (" + direction + ")", C.YELLOW))
    print("  OR High:    " + clr(str(or_high), C.WHITE, C.BOLD))
    print("  OR Low:     " + clr(str(or_low),  C.WHITE, C.BOLD))
    print("  OR Width:   " + clr(str(or_width) + " pts", C.YELLOW, C.BOLD) + "  " + or_warn)
    print("  Entry:      ~" + clr(str(round(entry_px,1)), C.WHITE)
          + "  " + clr("(candle close outside OR)", C.GRAY))
    if direction == "LONG":
        print("  Stop Loss:  " + clr(str(round(sl_px,1)) + "  (below OR Low, −" + str(int(or_width)) + "pts)", C.RED))
    else:
        print("  Stop Loss:  " + clr(str(round(sl_px,1)) + "  (above OR High, +" + str(int(or_width)) + "pts)", C.RED))
    print("  " + clr("Rule: SL goes on the OTHER side of the opening range", C.GRAY))

    _calc_shared_levels(entry_px, or_width, sl_px, direction, allow_scale=True)

    print(section("ORB RULES REMINDER", C.YELLOW))
    for r in [
        "Entry only on 5m candle CLOSE outside OR — no wicks",
        "No entries after 11:00 PM SGT",
        "Scale eligible: add 2 MNQ after +" + str(FA["scale_trigger_pts"]) + "pts (move SL to BE first)",
        "Max 2 trades per day across all sessions",
    ]: print("  " + clr("→", C.YELLOW) + " " + clr(r, C.GRAY))

def _calc_kz(session_name, session_color, time_str, allow_scale):
    """KZ calculator: SL goes behind the sweep wick, not the range boundary."""
    print(section(session_name.upper() + " LEVELS", session_color))
    try:
        kz_high  = float(input(clr("  KZ / Range High: ", C.WHITE)))
        kz_low   = float(input(clr("  KZ / Range Low:  ", C.WHITE)))
        raw_dir  = input(clr("  Direction (L=Long / S=Short): ", C.WHITE)).strip().upper()
        sweep_wick = float(input(clr("  Sweep wick extreme (SL goes just beyond this): ", C.WHITE)))
    except (ValueError, EOFError):
        print(clr("\n  Invalid input.", C.RED)); input("\n  Press Enter..."); return

    direction = "LONG" if raw_dir.startswith("L") else "SHORT"
    kz_width  = round(kz_high - kz_low, 1)
    entry_px  = kz_high if direction == "LONG" else kz_low
    # KZ SL: a few pts beyond the sweep wick (user enters the wick level)
    sl_buffer = 5.0
    sl_px     = round(sweep_wick - sl_buffer, 1) if direction == "LONG" \
                else round(sweep_wick + sl_buffer, 1)

    kz_warn = clr("✓ VALID", C.GREEN) if kz_width >= 20 else clr("⚠ Very narrow range", C.YELLOW)

    col = C.GREEN if direction == "LONG" else C.RED
    print(section(session_name + "  (" + direction + ")", C.YELLOW))
    print("  KZ High:      " + clr(str(kz_high), C.WHITE, C.BOLD))
    print("  KZ Low:       " + clr(str(kz_low),  C.WHITE, C.BOLD))
    print("  KZ Width:     " + clr(str(kz_width) + " pts", C.YELLOW, C.BOLD) + "  " + kz_warn)
    print("  Entry:        ~" + clr(str(round(entry_px,1)), C.WHITE)
          + "  " + clr("(5m candle close outside KZ after sweep)", C.GRAY))
    print("  Sweep wick:   " + clr(str(sweep_wick), C.YELLOW))
    print("  Stop Loss:    " + clr(str(sl_px) + "  (5pts beyond sweep wick)", C.RED))
    print("  " + clr("Rule: SL goes BEHIND the sweep wick, NOT at range boundary", C.GRAY))

    _calc_shared_levels(entry_px, kz_width, sl_px, direction, allow_scale=allow_scale)

    print(section("KZ RULES REMINDER", C.PURPLE))
    kz_rules = [
        "Entry only on 5m candle CLOSE outside KZ range after sweep",
        "Sweep must happen FIRST — then wait for the close",
        "SL is behind the sweep wick, not the KZ high/low",
        "Max 2 trades per day across all sessions",
    ]
    if not allow_scale:
        kz_rules.append(clr("NO SCALING in Asian KZ — 2 MNQ hard cap", C.RED))
    else:
        kz_rules.append("Scale eligible after +" + str(FA["scale_trigger_pts"]) + "pts (move SL to BE first)")
    for r in kz_rules:
        print("  " + clr("→", session_color) + " " + clr(r, C.GRAY))

def run_calculator():
    while True:
        clear()
        print(box_title("FUNDED ACCOUNT TRADE CALCULATOR", C.GREEN))
        print(clr("\n  " + sgt_str(), C.GRAY))
        scol, smsg = daily_status_msg()
        print("\n  " + clr("Daily Status: ", C.GRAY) + clr(smsg, scol))
        s, _ = daily_limit_status()
        if s in ("hard_loss", "profit_cap", "max_trades"):
            print(clr("\n  ⛔  " + smsg + "\n", C.RED, C.BOLD))
            input(clr("  Press Enter...", C.GRAY)); return

        print(section("SELECT STRATEGY", C.CYAN))
        print("  " + clr("1", C.WHITE, C.BOLD) + "  " + clr("NY ORB", C.GREEN)
              + "           " + clr("9:30–9:45 PM define · 9:45 PM+ entry · Scale eligible", C.GRAY))
        print("  " + clr("2", C.WHITE, C.BOLD) + "  " + clr("London Kill Zone", C.BLUE)
              + "    " + clr("3:00–5:00 PM · SL behind sweep wick · Scale eligible", C.GRAY))
        print("  " + clr("3", C.WHITE, C.BOLD) + "  " + clr("Asian Kill Zone", C.PURPLE)
              + "     " + clr("8:00–10:00 AM · SL behind sweep wick · NO scale", C.GRAY))
        print("  " + clr("0", C.WHITE, C.BOLD) + "  " + clr("Back", C.RED))
        print()

        choice = input(clr("  Select strategy > ", C.WHITE)).strip()
        if choice == "0":
            return
        elif choice == "1":
            clear()
            print(box_title("NY ORB CALCULATOR", C.GREEN))
            print(clr("  SL = opposite side of the opening range\n", C.GRAY))
            _calc_orb()
        elif choice == "2":
            clear()
            print(box_title("LONDON KILL ZONE CALCULATOR", C.BLUE))
            print(clr("  SL = 5pts beyond the sweep wick · Scale eligible\n", C.GRAY))
            _calc_kz("London Kill Zone", C.BLUE, "3:00–5:00 PM", allow_scale=True)
        elif choice == "3":
            clear()
            print(box_title("ASIAN KILL ZONE CALCULATOR", C.PURPLE))
            print(clr("  SL = 5pts beyond the sweep wick · NO scaling\n", C.GRAY))
            _calc_kz("Asian Kill Zone", C.PURPLE, "8:00–10:00 AM", allow_scale=False)
        else:
            continue

        print("\n  " + hr())
        input(clr("\n  Press Enter to return...", C.GRAY))

def run_prop_sizing():
    clear()
    print(box_title("FUNDED ACCOUNT — POSITION SIZING", C.CYAN))
    print(clr("\n  " + sgt_str() + "\n", C.GRAY))
    print(clr("  $50K Prop · MNQ · 2 Base → 4 Max · Scale on Strength\n", C.GRAY))

    print(section("ACCOUNT PARAMETERS", C.CYAN))
    try:
        account    = float(input(clr("  Account size (default 50000): ", C.WHITE)).strip() or "50000")
        daily_loss = float(input(clr("  Daily loss hard limit (default 1000): ", C.WHITE)).strip() or "1000")
        daily_warn = float(input(clr("  Daily loss warning (default 500): ", C.WHITE)).strip() or "500")
        profit_cap = float(input(clr("  Daily profit cap (default 1500): ", C.WHITE)).strip() or "1500")
        or_high    = float(input(clr("  Today's OR High (0 = use avg 150pt): ", C.WHITE)).strip() or "0")
        or_low     = float(input(clr("  Today's OR Low  (0 = use avg 150pt): ", C.WHITE)).strip() or "0")
    except (ValueError, EOFError):
        print(clr("\n  Invalid input.", C.RED)); input("\n  Press Enter..."); return

    if or_high > 0 and or_low > 0:
        or_width   = or_high - or_low; using_live = True
    else:
        or_width   = 150.0;            using_live = False

    p   = FA["pts_per_dollar"]
    wr  = 0.7456
    sl  = or_width * p * 2

    if or_width < 50:   or_lbl = clr(str(int(or_width)) + "pts  ✗ NO TRADE", C.RED, C.BOLD);   trade_ok = False
    elif or_width <= 200:or_lbl = clr(str(int(or_width)) + "pts  ✓ VALID",    C.GREEN, C.BOLD); trade_ok = True
    else:               or_lbl = clr(str(int(or_width)) + "pts  ✗ NO TRADE", C.RED, C.BOLD);   trade_ok = False

    p50_win = or_width * 0.50 * p * 1
    p70_win = or_width * 0.70 * p * 1
    run_win = or_width * p * 1
    ev_50   = wr * (p50_win + run_win) - (1-wr) * sl
    ev_70   = wr * (p70_win + run_win) - (1-wr) * sl
    warn_x  = daily_warn / sl if sl else 0
    hard_x  = daily_loss / sl if sl else 0
    d50     = profit_cap / ev_50 if ev_50 > 0 else float("inf")
    d70     = profit_cap / ev_70 if ev_70 > 0 else float("inf")

    orb_src = ("Live OR: " + str(or_high) + " / " + str(or_low)) if using_live else "Using avg OR: 150pts"
    w = width()
    print("\n  " + clr(orb_src, C.GRAY) + "   OR Width: " + or_lbl)

    print(section("2 MNQ BASE — SCENARIO COMPARISON", C.GREEN))
    rows = [
        ("$ per point (2 MNQ)",        "$4.00",               "$4.00"),
        ("SL hit (full stop)",          "−$" + str(int(sl)),   "−$" + str(int(sl))),
        ("Partial win (1 MNQ)",         "+$" + str(int(p50_win)) + " (" + str(int(or_width*0.5)) + "pts)",
                                         "+$" + str(int(p70_win)) + " (" + str(int(or_width*0.7)) + "pts)"),
        ("Runner win (1 MNQ)",          "+$" + str(int(run_win)), "+$" + str(int(run_win))),
        ("Total avg winner",            "+$" + str(int(p50_win+run_win)), "+$" + str(int(p70_win+run_win))),
        ("EV per trade",               ("+" if ev_50>=0 else "") + "$" + str(round(ev_50,2)),
                                        ("+" if ev_70>=0 else "") + "$" + str(round(ev_70,2))),
        ("Losses to $" + str(int(daily_warn)) + " warn", str(round(warn_x,1)) + "x", str(round(warn_x,1)) + "x"),
        ("Losses to $" + str(int(daily_loss)) + " hard", str(round(hard_x,1)) + "x", str(round(hard_x,1)) + "x"),
        ("Trades to $" + str(int(profit_cap)) + " cap",
          ("~" + str(round(d50,1))) if ev_50>0 else "NEG EV",
          ("~" + str(round(d70,1))) if ev_70>0 else "NEG EV"),
    ]
    print("  " + clr("METRIC".ljust(32), C.GRAY) + clr("PARTIAL 50%".ljust(22), C.BLUE) + clr("PARTIAL 70%", C.YELLOW))
    print("  " + clr("─" * w, C.GRAY))
    for label, v1, v2 in rows:
        c1 = C.GREEN if "+" in v1 else C.RED if "−" in v1 else C.WHITE
        c2 = C.GREEN if "+" in v2 else C.RED if "−" in v2 else C.WHITE
        print("  " + clr(label.ljust(32), C.GRAY) + clr(v1.ljust(22), c1) + clr(v2, c2))

    print(section("SCALE RULE  (2 MNQ → 4 MNQ)", C.CYAN))
    for r in [
        "Trigger:  Price moves +" + str(FA["scale_trigger_pts"]) + "pts in your favour",
        "Action:   Move ALL SL to breakeven FIRST → add 2 MNQ → total 4 MNQ",
        "After:    Partial 2 of 4 at 50–70% of remaining move",
        "DON'T scale: RTY lagging / within 60min of NY Lunch / after 11PM SGT",
        "DON'T scale: In Asian Kill Zone",
    ]: print("  " + clr("→", C.CYAN) + " " + clr(r, C.GRAY))

    print(section("FUNDED ACCOUNT DAILY RULES", C.RED))
    daily_rules = [
        ("Daily Loss Warning",   "$" + str(int(daily_warn)),   "Reduce size. Consider stopping."),
        ("Daily Loss Hard Stop", "$" + str(int(daily_loss)),   "CLOSE ALL. No more trades."),
        ("Daily Profit Cap",     "$" + str(int(profit_cap)),   "STOP TRADING. Log out."),
        ("Max Trades / Day",     str(FA["max_trades_day"]),     "No exceptions."),
        ("Overnight Rule",       "BE stop only",                "Only hold if SL past breakeven."),
        ("Payout eligibility",   str(FA["payout_streak"]) + "d ≥$" + str(FA["payout_min_day"]),
                                  "Max $" + str(FA["payout_max"]) + "/request"),
    ]
    for rule, val, note in daily_rules:
        print("  " + clr(rule.ljust(24), C.GRAY) + " " + clr(val.ljust(16), C.WHITE, C.BOLD) + " " + clr(note, C.GRAY))

    print("\n  " + clr("─" * w, C.GRAY))
    input(clr("\n  Press Enter to return...", C.GRAY))

def run_payout_tracker():
    while True:
        clear()
        print(box_title("PAYOUT TRACKER", C.GREEN))
        print(clr("\n  " + sgt_str() + "\n", C.GRAY))
        info       = check_payout_eligibility()
        pout_data  = payout_load()

        if info["eligible"]:
            print(clr("  ✅  PAYOUT ELIGIBLE — " + info["reason"], C.GREEN, C.BOLD))
        else:
            print(clr("  ⏳  NOT YET ELIGIBLE — " + info["reason"], C.YELLOW, C.BOLD))
        print()

        streak = info["streak"]; ps = FA["payout_streak"]
        s_fill = int(streak / ps * 20)
        s_bar  = clr("█" * s_fill, C.GREEN) + clr("░" * (20 - s_fill), C.GRAY)
        s_col  = C.GREEN if streak >= ps else C.YELLOW
        print("  Profitable day streak:  " + s_bar + "  " + clr(str(streak) + "/" + str(ps), s_col))

        net   = info["net"]
        tw    = info["total_withdrawn"]
        mp    = info["max_payout"]
        net_s = ("+" if net >= 0 else "") + "$" + str(abs(int(net)))
        print("  Net P&L (all time):     " + clr(net_s, C.GREEN if net > 0 else C.RED, C.BOLD))
        print("  Total withdrawn:        " + clr("$" + str(int(tw)), C.YELLOW))
        print("  Max next payout:        " + clr("$" + str(int(mp)), C.GREEN if mp > 0 else C.GRAY))
        print()

        # Recent daily P&L bars
        print(section("RECENT DAILY P&L  (last 14 days)", C.CYAN))
        days = info["sorted_days"][-14:] if info["sorted_days"] else []
        if days:
            max_abs = max(abs(info["days_map"].get(d, 0)) for d in days) or 1
            for d in reversed(days):
                dpnl = info["days_map"].get(d, 0)
                sign = "+" if dpnl >= 0 else ""
                qualifying = dpnl >= FA["payout_min_day"]
                col  = C.GREEN if qualifying else (C.RED if dpnl < 0 else C.YELLOW)
                bf   = int(abs(dpnl) / max_abs * 25)
                bar  = clr("█" * bf, col) + clr("░" * (25 - bf), C.GRAY)
                tick = clr(" ✓", C.GREEN) if qualifying else ""
                print("  " + clr(d, C.GRAY) + "  " + bar + "  " + clr(sign + "$" + str(abs(int(dpnl))), col) + tick)
        else:
            print(clr("  No trading days logged yet.", C.GRAY))

        payouts = pout_data.get("payouts", [])
        if payouts:
            print(section("PAYOUT HISTORY", C.PURPLE))
            for po in payouts[-8:]:
                pa = po["amount"]
                print("  " + clr(po["date"], C.GRAY) + "  "
                      + clr("+$" + str(int(pa)), C.GREEN, C.BOLD) + "  "
                      + clr(po.get("notes", ""), C.GRAY))

        print(section("PAYOUT RULES", C.YELLOW))
        for r in [
            str(FA["payout_streak"]) + " consecutive profitable days ≥ $" + str(FA["payout_min_day"]) + "/day",
            "Net profit must be > $0 (minus previous withdrawals)",
            "Max per payout request: $" + str(FA["payout_max"]),
            "After payout: streak resets — start fresh",
        ]: print(bullet(r, C.YELLOW, "→"))

        print(clr("\n  [1] Record payout    [2] Full P&L history    [0] Back\n", C.GRAY))
        choice = input(clr("  Select: ", C.WHITE)).strip()
        if choice == "0": break
        elif choice == "1":
            clear()
            print(box_title("RECORD PAYOUT", C.GREEN))
            info2 = check_payout_eligibility()
            if not info2["eligible"]:
                print(clr("\n  ⛔  Not eligible — " + info2["reason"] + "\n", C.RED))
                input(clr("  Press Enter...", C.GRAY)); continue
            mp2 = info2["max_payout"]
            print(clr("\n  Max available: $" + str(int(mp2)) + "\n", C.GREEN))
            try:
                amount = float(input(clr("  Payout amount: $", C.WHITE)))
                if amount > mp2: amount = mp2; print(clr("  Capped at $" + str(int(mp2)), C.YELLOW))
                notes  = input(clr("  Notes: ", C.WHITE)).strip()
                date   = now_sgt().strftime("%Y-%m-%d")
                pd2    = payout_load()
                pd2["payouts"].append({"date": date, "amount": amount, "notes": notes})
                pd2["total_withdrawn"] = pd2.get("total_withdrawn", 0) + amount
                payout_save(pd2)
                print(clr("\n  ✓ Payout of $" + str(int(amount)) + " recorded.", C.GREEN, C.BOLD))
            except (ValueError, EOFError):
                print(clr("\n  Cancelled.", C.YELLOW))
            input(clr("  Press Enter...", C.GRAY))
        elif choice == "2":
            clear()
            print(box_title("FULL DAILY P&L HISTORY", C.CYAN))
            info3 = check_payout_eligibility()
            sd    = info3["sorted_days"]
            if not sd:
                print(clr("\n  No days logged.\n", C.GRAY))
                input(clr("  Press Enter...", C.GRAY)); continue
            max_abs = max(abs(info3["days_map"][d]) for d in sd) or 1
            running = 0
            print("\n  " + "DATE".ljust(12) + "DAY P&L".ljust(12) + "RUNNING".ljust(12) + "BAR")
            print("  " + clr("─" * 65, C.GRAY))
            for d in sd:
                dpnl     = info3["days_map"][d]
                running += dpnl
                sign     = "+" if dpnl >= 0 else ""
                rsign    = "+" if running >= 0 else ""
                col      = C.GREEN if dpnl >= FA["payout_min_day"] else (C.RED if dpnl < 0 else C.YELLOW)
                bf       = int(abs(dpnl) / max_abs * 20)
                bar      = clr("█" * bf, col) + clr("░" * (20-bf), C.GRAY)
                tick     = clr(" ✓", C.GREEN) if dpnl >= FA["payout_min_day"] else ""
                run_col  = C.GREEN if running >= 0 else C.RED
                print("  " + clr(d, C.GRAY)
                      + " " + clr((sign + "$" + str(abs(int(dpnl)))).ljust(12), col)
                      + clr((rsign + "$" + str(abs(int(running)))).ljust(12), run_col)
                      + bar + tick)
            print("  " + clr("─" * 65, C.GRAY))
            rsign = "+" if running >= 0 else ""
            print("  " + clr("TOTAL", C.BOLD).ljust(12) + " "
                  + clr(rsign + "$" + str(abs(int(running))), C.GREEN if running >= 0 else C.RED, C.BOLD))
            print()
            input(clr("  Press Enter...", C.GRAY))

def run_checklist():
    data    = load_checklist()
    checked = data.get("checked", {})
    section_idx = 0
    while section_idx < len(CHECKLIST_SECTIONS):
        clear()
        print(box_title("DAILY PRE-TRADE CHECKLIST", C.GREEN))
        print(clr("\n  " + sgt_str(), C.GRAY))
        total = sum(len(s[2]) for s in CHECKLIST_SECTIONS)
        done  = len([v for v in checked.values() if v])
        pct   = int(done / total * 100) if total else 0
        fill  = int(pct / 100 * 40)
        bar   = clr("█" * fill, C.GREEN) + clr("░" * (40-fill), C.GRAY)
        print("\n  Progress: " + bar + " " + clr(str(done) + "/" + str(total) + "  (" + str(pct) + "%)", C.GREEN) + "\n")
        scol, smsg = daily_status_msg()
        print("  " + clr("Daily: ", C.GRAY) + clr(smsg, scol) + "\n")
        sec_title, sec_color, items = CHECKLIST_SECTIONS[section_idx]
        print("  " + clr("[ " + str(section_idx+1) + "/" + str(len(CHECKLIST_SECTIONS)) + " ]", C.BOLD, sec_color)
              + " " + clr(sec_title, C.WHITE, C.BOLD) + "\n")
        for ii, item in enumerate(items):
            k    = str(section_idx) + "-" + str(ii)
            done_item = checked.get(k, False)
            box  = clr("▣", C.GREEN) if done_item else clr("□", C.GRAY)
            print("  " + clr(str(ii+1).rjust(2) + ".", C.GRAY) + " " + box + " " + clr(item, C.GREEN if done_item else C.WHITE))
        print("\n  " + clr("─" * 50, C.GRAY))
        print(clr("  # to toggle  |  n=next  |  p=prev  |  r=reset  |  q=quit", C.GRAY))
        cmd = input(clr("\n  > ", C.WHITE)).strip().lower()
        if cmd == "q":   break
        elif cmd == "n": section_idx = min(section_idx + 1, len(CHECKLIST_SECTIONS) - 1)
        elif cmd == "p": section_idx = max(section_idx - 1, 0)
        elif cmd == "r":
            if input(clr("  Reset all? (y/n): ", C.RED)).strip().lower() == "y":
                checked = {}
        elif cmd.isdigit():
            ii = int(cmd) - 1
            if 0 <= ii < len(CHECKLIST_SECTIONS[section_idx][2]):
                k = str(section_idx) + "-" + str(ii)
                checked[k] = not checked.get(k, False)
        data["checked"] = checked
        save_checklist(data)
    clear()
    total = sum(len(s[2]) for s in CHECKLIST_SECTIONS)
    done  = len([v for v in checked.values() if v])
    if done == total:
        print(box_title("✓ ALL CHECKS COMPLETE — READY TO TRADE", C.GREEN))
    else:
        print(box_title("⚠  " + str(total - done) + " ITEMS REMAINING", C.YELLOW))
    print("\n  " + clr(str(done) + "/" + str(total) + " items completed", C.WHITE) + "\n")
    input(clr("  Press Enter to return...", C.GRAY))

# ─── TRADE EXPORT ──────────────────────────────────────────────────────────────
def export_trade_md(trade):
    t     = normalise_trade(trade)
    score, (letter, _), deductions, bonuses = grade_trade(t)
    fname = EXPORTS_DIR / (t["date"] + "_" + t["id"] + ".md")
    pnl_u = t.get("pnl_usd", 0)
    pnl_p = t.get("pnl_pts", 0)
    sign  = "+" if pnl_u >= 0 else ""
    sess  = {"ASIAN_KZ":"🌏 Asian KZ","LONDON_KZ":"🇬🇧 London KZ","NY_ORB":"🗽 NY ORB"}.get(t.get("session","NY_ORB"), t.get("session","NY_ORB"))
    out_e = {"WIN":"✅","LOSS":"❌","BE":"〰️","SCRATCH":"➖"}.get(t.get("outcome",""),"❓")
    dir_a = "🔺 LONG" if t.get("direction","").upper() == "LONG" else "🔻 SHORT"
    lines = [
        "# Trade Journal — " + t["id"],
        "",
        "| Field | Value |",
        "|-------|-------|",
        "| **Date** | " + t["date"] + " |",
        "| **Session** | " + sess + " |",
        "| **Entry time** | " + t.get("entry_time","—") + " SGT |",
        "| **Direction** | " + dir_a + " |",
        "| **Outcome** | " + out_e + " " + t.get("outcome","—") + " |",
        "| **Grade** | **" + letter + "** (" + str(score) + "/100) |",
        "| **Contracts** | " + str(t.get("contracts",2)) + " → " + str(t.get("final_contracts",2)) + " MNQ |",
        "| **Scaled** | " + ("✅ Yes" if t.get("scaled")=="Y" else "❌ No") + " |",
        "",
        "## Opening Range",
        "",
        "| | |", "|--|--|",
        "| OR High | " + str(t.get("or_high","—")) + " |",
        "| OR Low  | " + str(t.get("or_low","—")) + " |",
        "| OR Width | **" + str(t.get("or_width","—")) + " pts** |",
        "| Valid (50–200)? | " + ("✅" if 50 <= t.get("or_width",0) <= 200 else "❌") + " |",
        "",
        "## Trade Levels",
        "",
        "| Level | Price |", "|-------|-------|",
        "| Entry | " + str(t.get("entry_price","—")) + " |",
        "| Stop Loss | " + str(t.get("sl_price","—")) + " |",
        "| Partial target | " + str(t.get("tp1_price","—")) + " |",
        "| Full target | " + str(t.get("tp2_price","—")) + " |",
        "| Exit | " + str(t.get("exit_price","—")) + " |",
        "",
        "## Result",
        "",
        "| Metric | Value |", "|--------|-------|",
        "| P&L (pts) | " + sign + str(pnl_p) + " |",
        "| P&L ($) | " + sign + "$" + str(abs(int(pnl_u))) + " |",
        "| R:R | " + str(t.get("rr_achieved","—")) + " |",
        "| Hold (min) | " + str(t.get("hold_mins","—")) + " |",
        "| Partial taken | " + ("✅" if t.get("partial_taken")=="Y" else "❌") + " |",
        "| SL moved wider | " + ("⚠️ YES" if t.get("moved_sl_wider") else "No") + " |",
        "",
        "## Grade: " + letter + " (" + str(score) + "/100)",
        "",
    ]
    if deductions:
        lines.append("### ⬇ Deductions")
        for d in deductions: lines.append("- " + d)
        lines.append("")
    if bonuses:
        lines.append("### ⬆ Bonuses")
        for b in bonuses: lines.append("- " + b)
        lines.append("")
    lines += [
        "## Notes", "",
        t.get("notes", "_No notes._"), "",
        "---",
        "*Generated: " + now_sgt().strftime("%d %b %Y %H:%M SGT") + "*",
    ]
    fname.write_text("\n".join(lines))
    return fname

def export_monthly_summary(data, year_month):
    trades = [t for t in data["trades"] if t["date"].startswith(year_month)]
    if not trades: return None
    fname    = EXPORTS_DIR / (year_month + "_summary.md")
    wins     = [t for t in trades if t.get("outcome")=="WIN"]
    losses   = [t for t in trades if t.get("outcome")=="LOSS"]
    bes      = [t for t in trades if t.get("outcome")=="BE"]
    total_u  = sum(t.get("pnl_usd",0) for t in trades)
    wr       = len(wins)/len(trades)*100 if trades else 0
    ag       = sum(grade_trade(normalise_trade(t))[0] for t in trades)/len(trades) if trades else 0
    scaled   = [t for t in trades if normalise_trade(t).get("scaled")=="Y"]
    sign     = "+" if total_u >= 0 else ""

    lines = [
        "# Monthly Summary — " + year_month, "",
        "| Metric | Value |", "|--------|-------|",
        "| Total Trades | " + str(len(trades)) + " |",
        "| Wins | " + str(len(wins)) + " ✅ |",
        "| Losses | " + str(len(losses)) + " ❌ |",
        "| Breakeven | " + str(len(bes)) + " 〰️ |",
        "| Win Rate | " + str(round(wr,1)) + "% |",
        "| Net P&L | " + sign + "$" + str(abs(int(total_u))) + " |",
        "| Scaled trades | " + str(len(scaled)) + " |",
        "| Avg Grade | " + str(int(ag)) + "/100 |",
        "",
        "## Trade Log", "",
        "| ID | Date | Session | Dir | OR | P&L$ | Scaled | Grade |",
        "|----|------|---------|-----|----|------|--------|-------|",
    ]
    for t in trades:
        nt   = normalise_trade(t)
        pnl  = nt.get("pnl_usd",0)
        ps   = "+" if pnl >= 0 else ""
        sc, (lt,_),_,_ = grade_trade(nt)
        sess_s = {"ASIAN_KZ":"Asia","LONDON_KZ":"London","NY_ORB":"ORB"}.get(nt.get("session","NY_ORB"),"ORB")
        lines.append("| " + nt["id"] + " | " + nt["date"] + " | " + sess_s
                     + " | " + nt.get("direction","—")[:5]
                     + " | " + str(nt.get("or_width","—")) + "pts"
                     + " | " + ps + "$" + str(abs(int(pnl)))
                     + " | " + ("✅" if nt.get("scaled")=="Y" else "—")
                     + " | " + lt + "(" + str(sc) + ") |")
    lines += ["", "---", "*Generated: " + now_sgt().strftime("%d %b %Y %H:%M SGT") + "*"]
    fname.write_text("\n".join(lines))
    return fname

# ─── LOG NEW TRADE ──────────────────────────────────────────────────────────────
def _pick_strategy():
    """Show strategy picker, return session key or None to cancel."""
    print(section("SELECT STRATEGY", C.CYAN))
    print("  " + clr("1", C.WHITE, C.BOLD) + "  " + clr("NY ORB", C.GREEN)
          + "           " + clr("9:45 PM+ · SL = opposite OR side · Scale eligible", C.GRAY))
    print("  " + clr("2", C.WHITE, C.BOLD) + "  " + clr("London Kill Zone", C.BLUE)
          + "    " + clr("3:00–5:00 PM · SL behind sweep wick · Scale eligible", C.GRAY))
    print("  " + clr("3", C.WHITE, C.BOLD) + "  " + clr("Asian Kill Zone", C.PURPLE)
          + "     " + clr("8:00–10:00 AM · SL behind sweep wick · NO scale", C.GRAY))
    print("  " + clr("0", C.WHITE, C.BOLD) + "  " + clr("Cancel", C.RED))
    print()
    choice = input(clr("  Select > ", C.WHITE)).strip()
    return {"1": "NY_ORB", "2": "LONDON_KZ", "3": "ASIAN_KZ"}.get(choice, None)

def journal_log_trade():
    clear()
    print(box_title("LOG NEW TRADE", C.GREEN))
    print(clr("\n  " + sgt_str() + "\n", C.GRAY))
    scol, smsg = daily_status_msg()
    print("  " + clr("Daily Status: ", C.GRAY) + clr(smsg, scol) + "\n")
    s, _ = daily_limit_status()
    if s in ("hard_loss", "profit_cap"):
        print(clr("\n  ⛔  " + smsg + "\n", C.RED, C.BOLD))
        input(clr("  Press Enter...", C.GRAY)); return

    # ── Strategy picker ──────────────────────────────────────────────────────
    session = _pick_strategy()
    if session is None:
        return

    SESS_META = {
        "NY_ORB":     ("NY ORB",          C.GREEN,  "9:30–9:45 PM define · 9:45 PM+ entry"),
        "LONDON_KZ":  ("London Kill Zone", C.BLUE,   "3:00–5:00 PM · SL behind sweep wick"),
        "ASIAN_KZ":   ("Asian Kill Zone",  C.PURPLE, "8:00–10:00 AM · SL behind sweep wick · NO scale"),
    }
    sess_label, sess_col, sess_hint = SESS_META[session]
    is_orb       = session == "NY_ORB"
    allow_scale  = session != "ASIAN_KZ"

    clear()
    print(box_title("LOG TRADE — " + sess_label.upper(), sess_col))
    print(clr("\n  " + sess_hint, C.GRAY))
    print(clr("  " + sgt_str() + "\n", C.GRAY))

    data = journal_load()
    try:
        # ── Date / time ──────────────────────────────────────────────────────
        print(section("SESSION", sess_col))
        today      = now_sgt().strftime("%Y-%m-%d")
        date       = ask("Date (YYYY-MM-DD)", today)
        entry_time = ask("Entry time SGT (e.g. 21:52)",
                         "21:45" if is_orb else ("15:20" if session == "LONDON_KZ" else "08:30"))

        # ── Range input — label changes per strategy ──────────────────────────
        if is_orb:
            print(section("OPENING RANGE  (15m candle)", C.YELLOW))
            print(clr("  Define the 9:30–9:45 PM candle. Enter ONLY on 5m close OUTSIDE this range.\n", C.GRAY))
            range_label_hi = "OR High (top of 15m candle)"
            range_label_lo = "OR Low  (bottom of 15m candle)"
        else:
            kz_name = "London" if session == "LONDON_KZ" else "Asian"
            print(section(kz_name.upper() + " KILL ZONE RANGE", C.YELLOW))
            print(clr("  Define the KZ high/low. Enter on 5m close AFTER a sweep of one side.\n", C.GRAY))
            range_label_hi = kz_name + " KZ High"
            range_label_lo = kz_name + " KZ Low"

        or_high  = float(ask(range_label_hi, validator=vfloat))
        or_low   = float(ask(range_label_lo, validator=vfloat))
        or_width = round(or_high - or_low, 1)

        # ORB-specific width check
        if is_orb:
            if not (50 <= or_width <= 200):
                print(clr("\n  ⚠  OR width " + str(or_width) + "pts OUTSIDE 50–200pt zone.", C.RED, C.BOLD))
                print(clr("  Trade logged and graded with penalty.\n", C.YELLOW))
        else:
            print(clr("  Range width: " + str(or_width) + "pts\n", C.GRAY))

        # ── Trade details ─────────────────────────────────────────────────────
        print(section("TRADE DETAILS", C.GREEN))
        direction   = ask("Direction (LONG/SHORT)",
                          validator=vchoice("LONG","SHORT","long","short")).upper()
        entry_price = float(ask("Entry price", validator=vfloat))

        # SL guidance differs per strategy
        if is_orb:
            sl_hint = "below OR Low" if direction == "LONG" else "above OR High"
            auto_sl = round(or_low if direction == "LONG" else or_high, 1)
            print(clr("  ORB rule: SL goes on opposite side of range (" + sl_hint + ")", C.GRAY))
        else:
            sweep_side = "LOW" if direction == "LONG" else "HIGH"
            print(clr("  KZ rule: SL goes 5pts BEYOND the sweep wick (not the range boundary)", C.YELLOW))
            print(clr("  e.g. if sweep wick low = 19840, SL long = 19835", C.GRAY))
            sweep_wick = float(ask("Sweep wick extreme price", validator=vfloat))
            sl_buf     = 5.0
            auto_sl    = round(sweep_wick - sl_buf if direction == "LONG"
                               else sweep_wick + sl_buf, 1)
            print(clr("  Auto SL: " + str(auto_sl) + "  (5pts beyond wick)", C.CYAN))

        def vint(v):
            try:    int(v); return True
            except: return "Must be a whole number."

        sl_price    = float(ask("SL price  [Enter=accept, or type new price]", str(auto_sl), vfloat))
        contracts   = int(ask("Base contracts (MNQ)", str(FA["base_contracts"]), vint))
        sl_dist     = abs(entry_price - sl_price)

        # Auto-calculate target levels based on range width
        if direction == "LONG":
            tp1 = round(entry_price + or_width * 0.50, 1)
            tp2 = round(entry_price + or_width, 1)
            sc_lv = round(entry_price + FA["scale_trigger_pts"], 1)
        else:
            tp1 = round(entry_price - or_width * 0.50, 1)
            tp2 = round(entry_price - or_width, 1)
            sc_lv = round(entry_price - FA["scale_trigger_pts"], 1)

        print(clr("\n  Auto-levels (based on range width " + str(or_width) + "pts):", C.GRAY))
        print(clr("  Partial 50%:   " + str(tp1), C.GREEN))
        print(clr("  Full target:   " + str(tp2), C.GREEN))
        if allow_scale:
            print(clr("  Scale trigger: " + str(sc_lv) + "  (move SL to BE, then add 2 MNQ)", C.CYAN))
        else:
            print(clr("  Scaling:       NOT ALLOWED in Asian KZ", C.RED))
        print(clr("  Press Enter to accept each level, or type a new price to override.\n", C.GRAY))

        tp1_price = float(ask("Partial target  [Enter=accept]", str(tp1), vfloat))
        tp2_price = float(ask("Full target     [Enter=accept]", str(tp2), vfloat))

        # ── Outcome ───────────────────────────────────────────────────────────
        print(section("OUTCOME", C.PURPLE))
        outcome       = ask("Outcome (WIN/LOSS/BE/SCRATCH)",
                            validator=vchoice("WIN","LOSS","BE","SCRATCH",
                                             "win","loss","be","scratch")).upper()
        exit_price    = float(ask("Exit price", validator=vfloat))
        exit_time     = ask("Exit time SGT", "—")
        partial_taken = ask("Partial close taken? (Y/N)", "Y",
                            vchoice("Y","N","y","n")).upper()

        if allow_scale:
            scaled = ask("Did you scale (+2 MNQ)? (Y/N)", "N",
                         vchoice("Y","N","y","n")).upper()
            scale_moved_be = "N"
            if scaled == "Y":
                scale_moved_be = ask("Moved SL to BE before scaling? (Y/N)", "Y",
                                     vchoice("Y","N","y","n")).upper()
        else:
            scaled         = "N"
            scale_moved_be = "N"
            print(clr("  Scaling: N/A (not allowed in Asian KZ)", C.GRAY))

        final_contracts = int(ask("Final contracts at exit",
                                  str(contracts if scaled == "N" else FA["max_contracts"]), vint))

        if direction == "LONG":
            pnl_pts = round(exit_price - entry_price, 1)
        else:
            pnl_pts = round(entry_price - exit_price, 1)

        pnl_usd = round(pnl_pts * FA["pts_per_dollar"] * final_contracts, 2)
        rr      = round(pnl_pts / sl_dist, 2) if sl_dist else 0

        sign = "+" if pnl_usd >= 0 else ""
        print(clr("\n  P&L: " + sign + "$" + str(abs(int(pnl_usd)))
                  + "  (" + sign + str(pnl_pts) + "pts)"
                  + "  |  R:R " + ("+" if rr >= 0 else "") + str(rr),
                  C.GREEN if pnl_usd >= 0 else C.RED))

        # ── Confluence ────────────────────────────────────────────────────────
        print(section("CONFLUENCE REVIEW", C.BLUE))
        bias       = ask("HTF Bias (BULL/BEAR/NEUTRAL)", "BULL",
                         vchoice("BULL","BEAR","NEUTRAL","bull","bear","neutral")).upper()
        asia_sweep = ask("Asia swept (BUY-SIDE/SELL-SIDE/NONE)", "BUY-SIDE")
        if session != "ASIAN_KZ":
            london_dir = ask("London direction (BULL/BEAR)", "BULL",
                             vchoice("BULL","BEAR","bull","bear")).upper()
        else:
            london_dir = "N/A"
        nq_signal  = ask("NQ signal (STRONG LONG / WEAK LONG / NEUTRAL / WEAK SHORT / STRONG SHORT)",
                         "STRONG LONG")
        es_confirm = ask("ES confirming? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        rty_ok     = ask("RTY not lagging? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        index_aligned = ask("All 4 indices aligned? (Y/N)", "Y",
                            vchoice("Y","N","y","n")).upper()
        followed_cl   = ask("Checklist completed? (Y/N)", "Y",
                            vchoice("Y","N","y","n")).upper()

        # ── Rule adherence ────────────────────────────────────────────────────
        print(section("RULE ADHERENCE", C.RED))
        entry_type     = ask("Entry on CLOSE or WICK?", "CLOSE",
                             vchoice("CLOSE","WICK","close","wick")).upper()
        moved_sl_wider = ask("Did you move SL wider? (Y/N)", "N",
                             vchoice("Y","N","y","n")).upper() == "Y"

        try:
            eh, em = [int(x) for x in entry_time.split(":")]
            xh, xm = [int(x) for x in exit_time.split(":")]
            hold_mins = (xh * 60 + xm) - (eh * 60 + em)
            if hold_mins < 0: hold_mins += 1440
        except: hold_mins = 0

        # ── Notes ─────────────────────────────────────────────────────────────
        print(section("NOTES", C.GRAY))
        print(clr("  Describe setup, emotions, mistakes, lessons. Blank line to finish.\n", C.GRAY))
        note_lines = []
        while True:
            line = input(clr("  > ", C.WHITE))
            if not line.strip(): break
            note_lines.append(line)

        # ── Build trade record ─────────────────────────────────────────────────
        trade = {
            "id":                  journal_next_id(data),
            "date":                date,
            "session":             session,
            "entry_time":          entry_time,
            "exit_time":           exit_time,
            "hold_mins":           hold_mins,
            "direction":           direction,
            "or_high":             or_high,
            "or_low":              or_low,
            "or_width":            or_width,
            "entry_price":         entry_price,
            "sl_price":            sl_price,
            "tp1_price":           tp1_price,
            "tp2_price":           tp2_price,
            "exit_price":          exit_price,
            "contracts":           contracts,
            "final_contracts":     final_contracts,
            "scaled":              scaled,
            "scale_moved_sl_be":   scale_moved_be,
            "outcome":             outcome,
            "partial_taken":       partial_taken,
            "pnl_pts":             pnl_pts,
            "pnl_usd":             pnl_usd,
            "rr_achieved":         rr,
            "bias":                bias,
            "asia_sweep":          asia_sweep,
            "london_dir":          london_dir,
            "nq_signal":           nq_signal,
            "es_confirm":          es_confirm,
            "rty_ok":              rty_ok,
            "index_aligned":       index_aligned,
            "followed_checklist":  followed_cl,
            "entry_type":          entry_type,
            "moved_sl_wider":      moved_sl_wider,
            "notes":               "\n".join(note_lines),
            "logged_at":           now_sgt().strftime("%Y-%m-%d %H:%M SGT"),
        }

        score, (letter, gcol), deductions, bonuses = grade_trade(trade)
        clear()
        print(box_title("TRADE SUMMARY — " + trade["id"], sess_col))
        sign = "+" if pnl_usd >= 0 else ""
        print("\n  Strategy: " + clr(sess_label, sess_col, C.BOLD)
              + "  |  Date: " + date + "  |  Direction: " + direction)
        print("  Range Width: " + str(or_width) + "pts"
              + "  |  Contracts: " + str(contracts) + "→" + str(final_contracts)
              + "  |  Scaled: " + scaled)
        print("  Outcome: " + outcome + "  |  P&L: "
              + clr(sign + "$" + str(abs(int(pnl_usd))), C.GREEN if pnl_usd >= 0 else C.RED, C.BOLD))
        print("\n  Trade Grade: " + clr(letter + "  (" + str(score) + "/100)", gcol, C.BOLD))
        for d in deductions: print(clr("    ▼ " + d, C.RED))
        for b in bonuses:    print(clr("    ▲ " + b, C.GREEN))

        # Post-trade daily limit warning
        try:
            existing_pnl, _ = get_today_pnl()
            new_pnl = existing_pnl + pnl_usd
        except: new_pnl = pnl_usd
        if new_pnl <= -FA["daily_loss_warn"]:
            print(clr("\n  ⚠  Post-trade daily P&L ≈ $" + str(int(new_pnl))
                      + " — approaching loss limit.", C.YELLOW))

        print()
        confirm = ask("Save this trade? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        if confirm == "Y":
            data["trades"].append(trade)
            journal_save(data)
            export_trade_md(trade)
            export_monthly_summary(data, date[:7])
            print(clr("\n  ✓ Trade " + trade["id"] + " saved.", C.GREEN, C.BOLD))
            print(clr("  ✓ Exports updated in: " + str(EXPORTS_DIR), C.GRAY))
        else:
            print(clr("\n  Trade discarded.", C.YELLOW))

    except (KeyboardInterrupt, EOFError):
        print(clr("\n\n  Cancelled.", C.YELLOW))
    input(clr("\n  Press Enter to return...", C.GRAY))

# ─── JOURNAL VIEW & STATS ──────────────────────────────────────────────────────
def journal_stats():
    clear()
    print(box_title("PERFORMANCE STATISTICS", C.CYAN))
    data   = journal_load()
    trades = data["trades"]
    if not trades:
        print(clr("\n  No trades to analyse.\n", C.YELLOW))
        input(clr("  Press Enter...", C.GRAY)); return

    norm = [normalise_trade(t) for t in trades]
    wins   = [t for t in norm if t.get("outcome")=="WIN"]
    losses = [t for t in norm if t.get("outcome")=="LOSS"]
    bes    = [t for t in norm if t.get("outcome")=="BE"]
    wr     = len(wins)/len(norm)*100
    win_u  = [t.get("pnl_usd",0) for t in wins]
    loss_u = [t.get("pnl_usd",0) for t in losses]
    all_u  = [t.get("pnl_usd",0) for t in norm]
    avg_w  = sum(win_u)/len(win_u) if win_u else 0
    avg_l  = sum(loss_u)/len(loss_u) if loss_u else 0
    pf     = abs(avg_w/avg_l) if avg_l else 0
    net    = sum(all_u)
    ag     = sum(grade_trade(t)[0] for t in norm)/len(norm)
    scaled_n = len([t for t in norm if t.get("scaled")=="Y"])

    # Streak
    best_w = 0; worst_l = 0; cur = 0; last_o = None
    for t in norm:
        o = t.get("outcome","")
        if o == last_o: cur += 1
        else:           cur = 1; last_o = o
        if o == "WIN":  best_w  = max(best_w, cur)
        if o == "LOSS": worst_l = max(worst_l, cur)

    net_s = ("+" if net >= 0 else "") + "$" + str(abs(int(net)))
    print(section("OVERALL", C.GREEN))
    stats = [
        ("Total Trades",      str(len(norm))),
        ("Win / Loss / BE",   str(len(wins)) + "W  " + str(len(losses)) + "L  " + str(len(bes)) + "BE"),
        ("Win Rate",          str(round(wr,1)) + "%"),
        ("Net P&L",           net_s),
        ("Avg Win",           "+$" + str(abs(int(avg_w)))),
        ("Avg Loss",          "−$" + str(abs(int(avg_l)))),
        ("Profit Factor",     str(round(pf,2))),
        ("Best Win Streak",   str(best_w)),
        ("Worst Loss Streak", str(worst_l)),
        ("Avg Grade",         str(int(ag)) + "/100"),
        ("Scaled trades",     str(scaled_n) + " (" + str(int(scaled_n/len(norm)*100)) + "%)"),
    ]
    for label, val in stats:
        col = C.GREEN if ("+" in val or ("%" in val and float(''.join(c for c in val if c in "0123456789.") or "0") > 65)) else C.WHITE
        print("  " + clr(label.ljust(22), C.GRAY) + " " + clr(val, col, C.BOLD))

    print(section("BY SESSION", C.PURPLE))
    for sess in ["ASIAN_KZ","LONDON_KZ","NY_ORB"]:
        st = [t for t in norm if t.get("session")==sess]
        if st:
            sw   = [t for t in st if t.get("outcome")=="WIN"]
            swr  = len(sw)/len(st)*100
            spnl = sum(t.get("pnl_usd",0) for t in st)
            sign = "+" if spnl >= 0 else ""
            col  = C.GREEN if swr >= 65 else C.YELLOW if swr >= 50 else C.RED
            print("  " + clr(sess.ljust(12), C.GRAY)
                  + " " + clr(str(len(st)) + " trades", C.WHITE)
                  + "  WR " + clr(str(round(swr,0)) + "%", col)
                  + "  Net " + clr(sign + "$" + str(abs(int(spnl))), C.GREEN if spnl>=0 else C.RED))

    print(section("WIN RATE BY OR WIDTH", C.YELLOW))
    for label, lo, hi in [("50–80",50,80),("80–120",80,120),("120–160",120,160),("160–200",160,200)]:
        bt = [t for t in norm if lo <= t.get("or_width",0) < hi]
        if bt:
            bw  = [t for t in bt if t.get("outcome")=="WIN"]
            bwr = len(bw)/len(bt)*100
            bar = "█" * int(bwr/5)
            col = C.GREEN if bwr >= 70 else C.YELLOW if bwr >= 55 else C.RED
            print("  " + clr((label+"pts").ljust(12), C.GRAY) + " " + clr(bar.ljust(20), col)
                  + " " + clr(str(round(bwr,0)) + "% (" + str(len(bt)) + " trades)", col))

    print("\n  " + clr("Journal: " + str(JOURNAL_DIR), C.GRAY))
    input(clr("\n  Press Enter...", C.GRAY))

def journal_view():
    while True:
        clear()
        print(box_title("TRADE JOURNAL", C.CYAN))
        data   = journal_load()
        trades = data["trades"]
        print(clr("\n  " + str(len(trades)) + " trades  ·  " + str(TRADES_FILE) + "\n", C.GRAY))

        if not trades:
            print(clr("  No trades yet. Use [1] to log your first trade.\n", C.YELLOW))
        else:
            norm    = [normalise_trade(t) for t in trades]
            wins    = [t for t in norm if t.get("outcome")=="WIN"]
            losses  = [t for t in norm if t.get("outcome")=="LOSS"]
            bes     = [t for t in norm if t.get("outcome")=="BE"]
            total_u = sum(t.get("pnl_usd",0) for t in norm)
            wr      = len(wins)/len(norm)*100 if norm else 0
            sign    = "+" if total_u >= 0 else ""
            print("  " + clr("W",C.GREEN,C.BOLD) + " " + str(len(wins))
                  + "  " + clr("L",C.RED,C.BOLD) + " " + str(len(losses))
                  + "  " + clr("BE",C.YELLOW,C.BOLD) + " " + str(len(bes))
                  + "  " + clr("WR",C.CYAN,C.BOLD) + " " + str(round(wr,1)) + "%"
                  + "  " + clr("Net",C.GRAY) + " "
                  + clr(sign + "$" + str(abs(int(total_u))), C.GREEN if total_u>=0 else C.RED, C.BOLD) + "\n")

            recent = norm[-10:]
            w = width()
            print("  " + clr("─" * w, C.GRAY))
            print("  " + clr("ID".ljust(9),C.GRAY) + clr("Date".ljust(12),C.GRAY)
                  + clr("Sess".ljust(10),C.GRAY) + clr("Dir".ljust(7),C.GRAY)
                  + clr("OR".ljust(9),C.GRAY) + clr("Entry".ljust(10),C.GRAY)
                  + clr("P&L$".ljust(10),C.GRAY) + clr("Sc".ljust(4),C.GRAY)
                  + clr("Grade",C.GRAY))
            print("  " + clr("─" * w, C.GRAY))
            for t in recent:
                pnl  = t.get("pnl_usd", 0)
                sign = "+" if pnl >= 0 else ""
                sc, (lt, gcol), _, _ = grade_trade(t)
                ocol = C.GREEN if t.get("outcome")=="WIN" else C.RED if t.get("outcome")=="LOSS" else C.YELLOW
                dcol = C.GREEN if t.get("direction")=="LONG" else C.RED
                sess_s = {"ASIAN_KZ":"Asia","LONDON_KZ":"London","NY_ORB":"ORB"}.get(t.get("session","NY_ORB"),"ORB")
                sc_s   = clr("✓",C.CYAN) if t.get("scaled")=="Y" else clr("─",C.GRAY)
                print("  " + clr(t["id"].ljust(9),C.WHITE)
                      + clr(t["date"].ljust(12),C.GRAY)
                      + clr(sess_s.ljust(10),C.PURPLE)
                      + clr(t.get("direction","—")[:5].ljust(7),dcol)
                      + clr((str(t.get("or_width","—"))+"pts").ljust(9),C.YELLOW)
                      + clr(str(t.get("entry_price","—")).ljust(10),C.WHITE)
                      + clr((sign+"$"+str(abs(int(pnl)))).ljust(10),C.GREEN if pnl>=0 else C.RED)
                      + sc_s.ljust(4)
                      + clr(lt+"("+str(sc)+")",gcol))
            print("  " + clr("─" * w, C.GRAY))

        print(clr("\n  [1] Log Trade   [2] Stats   [3] Export Month   [4] Export All   [0] Back\n", C.GRAY))
        choice = input(clr("  Select: ", C.WHITE)).strip()
        if choice == "0":   break
        elif choice == "1": journal_log_trade()
        elif choice == "2": journal_stats()
        elif choice == "3":
            data = journal_load()
            months = sorted(set(t["date"][:7] for t in data["trades"]))
            if not months:
                print(clr("  No trades to export.", C.YELLOW))
                input(clr("  Press Enter...", C.GRAY)); continue
            clear(); print(box_title("EXPORT MONTHLY SUMMARY", C.CYAN))
            for i, m in enumerate(months, 1):
                cnt = len([t for t in data["trades"] if t["date"].startswith(m)])
                print("  " + clr(str(i), C.WHITE, C.BOLD) + "  " + m + "  (" + str(cnt) + " trades)")
            print()
            ch = input(clr("  Select month: ", C.WHITE)).strip()
            if ch.isdigit():
                idx = int(ch) - 1
                if 0 <= idx < len(months):
                    path = export_monthly_summary(data, months[idx])
                    print(clr("\n  ✓ Exported: " + str(path), C.GREEN))
            input(clr("  Press Enter...", C.GRAY))
        elif choice == "4":
            data = journal_load()
            if not data["trades"]:
                print(clr("  No trades.", C.YELLOW))
                input(clr("  Press Enter...", C.GRAY)); continue
            clear(); print(box_title("EXPORT ALL TRADES", C.CYAN))
            for t in data["trades"]:
                path = export_trade_md(t)
                print(clr("  ✓ " + t["id"] + "  →  " + path.name, C.GREEN))
            for ym in sorted(set(t["date"][:7] for t in data["trades"])):
                path = export_monthly_summary(data, ym)
                print(clr("  ✓ " + ym + " summary  →  " + path.name, C.CYAN))
            print(clr("\n  All exports saved to: " + str(EXPORTS_DIR), C.GRAY))
            input(clr("  Press Enter...", C.GRAY))

def run_journal():
    journal_view()

# ─── MAIN MENU ─────────────────────────────────────────────────────────────────
MENU_ITEMS = [
    ("1", "Daily Dashboard",        show_daily_dashboard,  C.CYAN),
    ("2", "Session Timeline",       show_sessions,         C.BLUE),
    ("3", "Kill Zone Guide",        show_kill_zones,       C.PURPLE),
    ("4", "Confluence Framework",   show_confluence,       C.GREEN),
    ("5", "Execution Steps",        show_execution,        C.CYAN),
    ("6", "Index Rotation",         show_indices,          C.YELLOW),
    ("7", "Exit Comparison",        show_exit_comparison,  C.YELLOW),
    ("8", "Trade Calculator",       run_calculator,        C.GREEN),
    ("9", "Prop Sizing  $50K MNQ",  run_prop_sizing,       C.CYAN),
    ("P", "Payout Tracker",         run_payout_tracker,    C.GREEN),
    ("C", "Daily Checklist",        run_checklist,         C.GREEN),
    ("J", "Trade Journal",          run_journal,           C.GREEN),
    ("0", "Exit",                   None,                  C.RED),
]

def main():
    while True:
        clear()
        w = width()
        t1 = "NAS100 / NQ — FUNDED ACCOUNT TRADING PLAN"
        t2 = "$50K Prop · 2→4 MNQ · Asian KZ + London KZ + NY ORB"
        print(box_title(t1, C.GREEN))
        pad = max(1, (w - len(t2) - 2) // 2)
        print(clr(" " * pad + t2, C.GRAY))
        print(clr("\n  " + sgt_str() + "\n", C.GRAY))

        now = now_sgt(); h = now.hour; m = now.minute
        if 8 <= h < 10:
            sess_s = clr("  🌏 ASIAN KILL ZONE — Mark highs/lows, watch for sweep", C.PURPLE)
        elif 15 <= h < 17:
            sess_s = clr("  🇬🇧 LONDON KILL ZONE — Set bias from Asia sweep", C.BLUE)
        elif h == 21 and m < 30:
            sess_s = clr("  ⚡ NY PRE-MARKET — Final index check", C.YELLOW)
        elif h == 21 and 30 <= m < 45:
            sess_s = clr("  ⚡ ORB WINDOW OPEN — Define range. DO NOT ENTER.", C.GREEN, C.BOLD)
        elif (h == 21 and m >= 45) or h == 22:
            sess_s = clr("  🎯 ENTRY ZONE — Watch for 5m candle close", C.GREEN)
        elif h == 23 or h == 0:
            sess_s = clr("  ⚠  NY LUNCH — No new entries", C.RED)
        else:
            sess_s = clr("  ○  Off-hours / Market closed", C.GRAY)
        print("  Now:" + sess_s + "\n")

        pnl, n_trades = get_today_pnl()
        scol, smsg    = daily_status_msg()
        info          = check_payout_eligibility()
        sign          = "+" if pnl >= 0 else ""
        print("  " + clr("Today:", C.GRAY) + " "
              + clr(sign + "$" + str(abs(int(pnl))), C.GREEN if pnl>=0 else C.RED, C.BOLD) + "  "
              + clr("Trades: " + str(n_trades) + "/" + str(FA["max_trades_day"]), C.YELLOW) + "  "
              + clr("Streak: " + str(info["streak"]) + "/" + str(FA["payout_streak"]) + "d", C.CYAN) + "  "
              + clr("● " + smsg[:48], scol) + "\n")

        print(clr("  " + "─" * (w//2), C.GRAY))
        for key, label, _, color in MENU_ITEMS:
            print("  " + clr("▸", color) + " " + clr(key.ljust(3), C.WHITE, C.BOLD) + " " + clr(label, color))
        print(clr("\n  " + "─" * (w//2), C.GRAY))
        print(clr("\n  NOT FINANCIAL ADVICE · PERSONAL USE ONLY · SGT UTC+8\n", C.GRAY, C.DIM))

        choice = input(clr("  Select > ", C.WHITE)).strip().upper()
        for key, _, fn, _ in MENU_ITEMS:
            if choice == key.upper():
                if fn is None:
                    clear(); print(clr("\n  Goodbye. Trade safe. 📊\n", C.GREEN)); sys.exit(0)
                fn(); break

if __name__ == "__main__":
    main()
