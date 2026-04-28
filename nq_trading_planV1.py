#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║         NAS100 / NQ — ENHANCED S2 ORB TRADING PLAN              ║
║         Strategy 2 · Opening Range Breakout · SGT UTC+8          ║
╚══════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ─── COLORS ────────────────────────────────────────────────────────────────────
class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    GREEN   = "\033[92m"
    RED     = "\033[91m"
    BLUE    = "\033[94m"
    YELLOW  = "\033[93m"
    PURPLE  = "\033[95m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    GRAY    = "\033[90m"
    BG_DARK = "\033[40m"

def clr(text, *codes):
    return "".join(codes) + str(text) + C.RESET

def clear():
    os.system('cls' if os.name == 'nt' else 'clear')

def width():
    try:
        return min(os.get_terminal_size().columns, 80)
    except:
        return 80

def hr(char="─", color=C.GRAY):
    return clr(char * width(), color)

def box_title(title, color=C.GREEN):
    w = width()
    pad = (w - len(title) - 4) // 2
    line = "═" * w
    return (
        clr(line, color) + "\n" +
        clr("║" + " " * pad + " " + title + " " + " " * (w - pad - len(title) - 4) + "║", color) + "\n" +
        clr(line, color)
    )

def section(title, color=C.CYAN):
    return f"\n{clr('▸ ' + title, C.BOLD, color)}\n{clr('─' * len(title + '▸ '), color)}"

def bullet(text, color=C.WHITE, symbol="•"):
    return f"  {clr(symbol, color)} {text}"

def tag(text, color=C.GREEN):
    return clr(f"[{text}]", C.BOLD, color)

# ─── SGT TIME ──────────────────────────────────────────────────────────────────
SGT = timezone(timedelta(hours=8))

def now_sgt():
    return datetime.now(SGT)

def sgt_str():
    return now_sgt().strftime("%A, %d %b %Y  %H:%M SGT")

# ─── CHECKLIST STORAGE ─────────────────────────────────────────────────────────
CHECKLIST_FILE = Path.home() / ".nq_checklist.json"

def load_checklist():
    if CHECKLIST_FILE.exists():
        try:
            data = json.loads(CHECKLIST_FILE.read_text())
            # Reset if it's a new day
            saved_date = data.get("date", "")
            today = now_sgt().strftime("%Y-%m-%d")
            if saved_date != today:
                return {"date": today, "checked": {}}
            return data
        except:
            pass
    return {"date": now_sgt().strftime("%Y-%m-%d"), "checked": {}}

def save_checklist(data):
    CHECKLIST_FILE.write_text(json.dumps(data))

# ─── DATA ──────────────────────────────────────────────────────────────────────
SESSION_TIMELINE = [
    ("8:00–10:00 AM",   "Tokyo / Asia",         "OBSERVE",  C.PURPLE,
     "Mark Asia HIGH + LOW. Which side got swept? Buy-side or sell-side?"),
    ("3:00–5:00 PM",    "London Killzone",       "PREPARE",  C.BLUE,
     "Mark London HIGH + LOW. London sweep of Asia Low → LONG bias for NY."),
    ("5:00–9:00 PM",    "London→NY Prep",        "PREPARE",  C.BLUE,
     "Watch price vs Asia+London levels. Set directional bias."),
    ("9:00–9:30 PM",    "NY Pre-Market",         "ALERT",    C.YELLOW,
     "Check ES, NQ, YM, RTY % change. Mark prev day H/L. Set alerts."),
    ("9:30–9:45 PM",    "⚡ ORB WINDOW",         "ACTIVE",   C.GREEN,
     "DEFINE ONLY. Mark 15m candle HIGH+LOW. DO NOT ENTER. Calc all levels."),
    ("9:45–11:00 PM",   "Entry Zone",            "TRADE",    C.GREEN,
     "Wait for 5m candle CLOSE outside OR. Confirm indices. Set SL immediately."),
    ("11PM–12:00 AM",   "Trade Management",      "MANAGE",   C.YELLOW,
     "Manage position. Move SL to BE after TP1. Trail remainder."),
    ("12:00–2:00 AM",   "⚠ NY Lunch",           "AVOID",    C.RED,
     "DEAD ZONE. No new entries. Move to breakeven. Consider early exit."),
    ("2:00–5:00 AM",    "NY Afternoon",          "CLOSE",    C.PURPLE,
     "Close ALL positions before 5:00 AM SGT. No exceptions."),
]

CONFLUENCE_T1 = [
    ("ORB Candle Close",   "5m candle must CLOSE outside OR High/Low — never just a wick."),
    ("Daily Bias Aligned", "H4/Daily structure confirms direction. HTF trend must agree."),
    ("Asia+London Context","Swept Asia/London Low → LONG. Swept High → SHORT."),
]
CONFLUENCE_T2 = [
    ("ES Confirmation",    "ES (S&P 500) moving same direction. If flat → skeptical."),
    ("RTY Not Lagging",    "Russell 2000 confirms risk appetite. RTY lagging = weak rally."),
    ("Prev Day H/L",       "Breakout aligns with sweep of prev day high or low."),
    ("VWAP Position",      "Entry side must align with VWAP. Above = bullish flow."),
]
CONFLUENCE_T3 = [
    ("YM Agreement",       "Dow Jones agrees → broad market strength confirmed."),
    ("ATR 200–500 pts",    "Below 200 = too quiet. Above 600 = size down to 0.5%."),
    ("OR Width 50–200pts", "< 50pts = NO TRADE. > 200pts = NO TRADE. Rule is absolute."),
    ("No Major News 60min","CPI/FOMC/NFP within 60 min of entry = skip or reduce."),
]
SKIP_CONDITIONS = [
    "CPI / FOMC / NFP within 60 min of entry",
    "OR width < 50 pts — NO TRADE (too narrow/choppy)",
    "ES moving OPPOSITE to NQ breakout direction",
    "RTY deeply red while NQ trying to rally",
    "Already took a trade today",
    "Daily loss limit (2%) already hit",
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
    ]),
    ("INDEX ROTATION CHECK", "9:00–9:30 PM SGT", C.BLUE, [
        "Open ES, NQ, YM, RTY side by side — check % change",
        "All 4 aligned = STRONG trend day — trust the ORB",
        "NQ pumping but RTY lagging = WEAK — TP1 only",
        "ES flat while NQ moves = likely fakeout — skip/reduce",
        "ES dumping while others hesitate = real selling",
        "All 4 at resistance together = fade incoming",
    ]),
    ("ORB WINDOW", "9:30–9:45 PM SGT", C.GREEN, [
        "DO NOT TOUCH chart — observe only",
        "After 9:45: record OR HIGH and OR LOW exactly",
        "Calculate OR WIDTH = High minus Low",
        "OR > 200 pts: NO TRADE — outside valid range",
        "OR < 50 pts: NO TRADE — outside valid range",
        "Pre-calculate TP1, TP2, TP3 and SL",
        "Set price alerts on OR High and OR Low",
    ]),
    ("ENTRY TRIGGER", "9:45 PM onwards", C.YELLOW, [
        "LONG: 5m candle CLOSES above OR High → enter on close",
        "SHORT: 5m candle CLOSES below OR Low → enter on close",
        "Wick only = NO ENTRY — must be candle close",
        "Breakout matches bias? → full size",
        "Breakout AGAINST bias? → half size, TP1 only",
        "No trigger by 11:00 PM SGT → NO TRADE today",
        "Set SL IMMEDIATELY after entry",
    ]),
    ("STOP LOSS PLACEMENT", "On entry", C.RED, [
        "LONG trade: SL below OR Low",
        "SHORT trade: SL above OR High",
        "Hard max SL = 2% of account — wider = skip",
        "NEVER move SL further away once set",
        "NEVER remove SL to 'give trade room'",
    ]),
]

INDEX_DECISIONS = [
    ("NQ↑ ES↑ YM↑ RTY↑",      "FULL SIZE LONG  — max conviction, trail to TP3",  tag("STRONG LONG",  C.GREEN)),
    ("NQ↓ ES↓ YM↓ RTY↓",      "FULL SIZE SHORT — max conviction, trail to TP3",  tag("STRONG SHORT", C.RED)),
    ("NQ↑ ES↑ YM↑ RTY↗ lag",  "LONG with caution — TP1 only, BE stop fast",       tag("WEAK LONG",    C.YELLOW)),
    ("NQ↑ ES flat RTY↓",       "SKIP — dangerous divergence",                      tag("SKIP",         C.RED)),
    ("NQ↓ OR break, ES still↑","SKIP short — ES not confirming",                   tag("SKIP",         C.RED)),
    ("All 4 at resistance",     "Fade incoming — look for reversal ORB",            tag("FADE",         C.PURPLE)),
]

EXIT_METHODS = {
    "A": {
        "name": "Method A — 20pt Partial + Breakeven",
        "color": C.BLUE,
        "desc": "Take 50% off at +20pts, move SL to breakeven, run remainder to 50% OR width.",
        "stats": [
            ("Win Rate",       "74.56%"),
            ("Avg Winner",     "+28 pts"),
            ("Avg Loser",      "−OR width"),
            ("Profit Factor",  "2.1"),
            ("Annual Pts",     "~420 pts"),
            ("Max Drawdown",   "~10%"),
            ("Consistency",    "Very High"),
            ("Best For",       "All days incl. choppy"),
        ],
        "pros": [
            "Locks in profit fast — never give back a winner",
            "Breakeven stop = nearly risk-free second half",
            "High psychological comfort, low anxiety",
            "Works on ALL days including low-conviction",
        ],
        "cons": [
            "Caps upside on strong trending days",
            "Leaves points on table on big moves",
            "20pt target may not hit on tight OR days",
        ],
        "monthly": [
            ("Mar 25",+38,16,4),("Apr 25",+42,15,5),("May 25",+35,14,4),
            ("Jun 25",+28,12,6),("Jul 25",+44,17,3),("Aug 25",+22,11,7),
            ("Sep 25",+31,13,5),("Oct 25",+48,18,3),("Nov 25",+51,19,2),
            ("Dec 25",+39,15,4),("Jan 26",+45,17,3),("Feb 26", -8, 9,10),
        ],
    },
    "B": {
        "name": "Method B — Key Zone Targets, Open SL",
        "color": C.YELLOW,
        "desc": "Hold full position to next key level (prev day H/L, session highs/lows).",
        "stats": [
            ("Win Rate",       "58–62%"),
            ("Avg Winner",     "+95 pts"),
            ("Avg Loser",      "−OR width"),
            ("Profit Factor",  "2.4"),
            ("Annual Pts",     "~680 pts"),
            ("Max Drawdown",   "~22%"),
            ("Consistency",    "Moderate"),
            ("Best For",       "Strong trend days only"),
        ],
        "pros": [
            "Captures full trend moves — 150–300+ pts on big days",
            "Higher annual point capture on trending markets",
            "Higher profit factor when executed correctly",
        ],
        "cons": [
            "Wide drawdowns — psychologically brutal",
            "~40% NQ days are double-breaks → full SL hit",
            "One bad week wipes multiple weeks of gains",
            "Requires iron discipline to hold through retracements",
        ],
        "monthly": [
            ("Mar 25",+52,13,7),("Apr 25",+78,14,6),("May 25",+61,12,7),
            ("Jun 25",-22, 9,11),("Jul 25",+95,15,5),("Aug 25",-45, 8,12),
            ("Sep 25",+42,11,7),("Oct 25",+110,16,4),("Nov 25",+125,18,2),
            ("Dec 25",+88,14,5),("Jan 26",+102,16,3),("Feb 26",-98, 7,14),
        ],
    },
}

CHECKLIST_SECTIONS = [
    ("ASIA SESSION  (8:00–10:00 AM SGT)", C.PURPLE, [
        "Mark Asia High and Asia Low on chart",
        "Note which side got swept (buy-side or sell-side)",
        "Asia range size noted (points)",
        "Any major Asian news that moved price?",
    ]),
    ("LONDON SESSION  (3:00–5:00 PM SGT)", C.BLUE, [
        "Mark London High and London Low",
        "London swept Asia High → SHORT bias for NY",
        "London swept Asia Low → LONG bias for NY",
        "London direction confirmed (bull/bear grind)?",
        "Daily + H4 bias checked and noted",
    ]),
    ("PRE-NY  (9:00–9:30 PM SGT)", C.YELLOW, [
        "Mark Previous Day High and Previous Day Low",
        "Check ES % change — confirming direction?",
        "Check NQ % change",
        "Check YM % change — blue chips agreeing?",
        "Check RTY % change — risk appetite confirmed?",
        "All 4 indices aligned? (Strong) or diverging? (Weak)",
        "Macro calendar: no high-impact news next 2 hours?",
        "Within weekly/daily loss limits?",
        "Mentally clear and ready to trade?",
    ]),
    ("ORB WINDOW  (9:30–9:45 PM SGT)", C.GREEN, [
        "Observing only — no entry during this window",
        "OR High recorded: ______",
        "OR Low recorded:  ______",
        "OR Width calculated: ______",
        "OR width between 50–200 pts? Outside = NO TRADE, close platform",
        "TP1 pre-calculated: ______",
        "TP2 pre-calculated: ______",
        "TP3 pre-calculated: ______",
        "SL level pre-calculated: ______",
        "Position size at 1% risk: ______",
    ]),
    ("ENTRY TRIGGER  (9:45 PM+)", C.YELLOW, [
        "5m candle CLOSED outside OR? (not just wick)",
        "Breakout direction matches bias?",
        "ES confirming the move?",
        "RTY not lagging (if going long)?",
        "Entry executed at candle close",
        "SL set IMMEDIATELY after entry",
        "TP1 alert set",
        "This is my only trade today",
    ]),
]

# ─── TRADE CALCULATOR ──────────────────────────────────────────────────────────
def run_calculator():
    clear()
    print(box_title("TRADE CALCULATOR", C.GREEN))
    print(clr(f"\n  {sgt_str()}", C.GRAY))

    print(section("ORB LEVELS", C.GREEN))
    try:
        or_high = float(input(clr("  Enter OR High: ", C.WHITE)))
        or_low  = float(input(clr("  Enter OR Low:  ", C.WHITE)))
        account = float(input(clr("  Account size ($): ", C.WHITE)))
        risk_pct= float(input(clr("  Risk % (default 1): ", C.WHITE) or "1") or 1)
    except (ValueError, EOFError):
        print(clr("\n  Invalid input.", C.RED))
        input("\n  Press Enter...")
        return

    or_width   = or_high - or_low
    risk_dollar= account * (risk_pct / 100)

    # Targets
    tp1_long   = or_high + 20
    tp2_long   = or_high + (or_width * 0.5)
    tp3_long   = or_high + or_width
    sl_long    = or_low

    tp1_short  = or_low - 20
    tp2_short  = or_low - (or_width * 0.5)
    tp3_short  = or_low - or_width
    sl_short   = or_high

    sl_dist_l  = or_high - or_low
    sl_dist_s  = or_high - or_low

    # OR width assessment
    if or_width < 50:
        or_warn = clr("✗ NO TRADE — too narrow (< 50pts)", C.RED, C.BOLD)
    elif or_width > 200:
        or_warn = clr("✗ NO TRADE — too wide (> 200pts)", C.RED, C.BOLD)
    else:
        or_warn = clr("✓ VALID — trade this OR", C.GREEN, C.BOLD)

    print(section("OPENING RANGE", C.YELLOW))
    print(f"  OR High:   {clr(or_high, C.WHITE, C.BOLD)}")
    print(f"  OR Low:    {clr(or_low,  C.WHITE, C.BOLD)}")
    print(f"  OR Width:  {clr(f'{or_width:.1f} pts', C.YELLOW, C.BOLD)}  {or_warn}")

    print(section("LONG SETUP  (trigger: 5m close ABOVE OR High)", C.GREEN))
    print(f"  Entry:     ~{clr(f'{or_high:.1f}', C.GREEN)}")
    print(f"  SL:        {clr(f'{sl_long:.1f}  (−{sl_dist_l:.0f} pts)', C.RED)}")
    print(f"  TP1:       {clr(f'{tp1_long:.1f}  (+20 pts)', C.GREEN)}   {clr('← Partial 50%, move SL to BE', C.GRAY)}")
    print(f"  TP2:       {clr(f'{tp2_long:.1f}  (+{tp2_long-or_high:.0f} pts)', C.GREEN)}   {clr('← 50% OR width', C.GRAY)}")
    print(f"  TP3:       {clr(f'{tp3_long:.1f}  (+{tp3_long-or_high:.0f} pts)', C.GREEN)}   {clr('← 100% OR width (trail)', C.GRAY)}")
    rr2l = (tp2_long - or_high) / sl_dist_l
    rr3l = (tp3_long - or_high) / sl_dist_l
    print(f"  R:R TP2:   {clr(f'{rr2l:.2f}:1', C.CYAN)}   R:R TP3: {clr(f'{rr3l:.2f}:1', C.CYAN)}")

    print(section("SHORT SETUP  (trigger: 5m close BELOW OR Low)", C.RED))
    print(f"  Entry:     ~{clr(f'{or_low:.1f}', C.RED)}")
    print(f"  SL:        {clr(f'{sl_short:.1f}  (+{sl_dist_s:.0f} pts)', C.RED)}")
    print(f"  TP1:       {clr(f'{tp1_short:.1f}  (−20 pts)', C.GREEN)}   {clr('← Partial 50%, move SL to BE', C.GRAY)}")
    print(f"  TP2:       {clr(f'{tp2_short:.1f}  (−{or_low-tp2_short:.0f} pts)', C.GREEN)}   {clr('← 50% OR width', C.GRAY)}")
    print(f"  TP3:       {clr(f'{tp3_short:.1f}  (−{or_low-tp3_short:.0f} pts)', C.GREEN)}   {clr('← 100% OR width (trail)', C.GRAY)}")
    rr2s = (or_low - tp2_short) / sl_dist_s
    print(f"  R:R TP2:   {clr(f'{rr2s:.2f}:1', C.CYAN)}")

    print(section("RISK / POSITION SIZE", C.PURPLE))
    print(f"  Account:   ${account:,.0f}")
    print(f"  Risk %:    {risk_pct}%  =  ${risk_dollar:,.0f}")
    print(f"  SL width:  {sl_dist_l:.0f} pts")
    # NQ micro = $2/pt, NQ mini = $20/pt
    micro = risk_dollar / (sl_dist_l * 2)
    mini  = risk_dollar / (sl_dist_l * 20)
    print(f"  MNQ (micro $2/pt): {clr(f'{micro:.2f} contracts', C.GREEN)}")
    print(f"  NQ  (mini $20/pt): {clr(f'{mini:.2f} contracts', C.YELLOW)}")

    print(f"\n  {hr()}")
    input(clr("\n  Press Enter to return to menu...", C.GRAY))

# ─── SHOW SESSION TIMELINE ─────────────────────────────────────────────────────
def show_sessions():
    clear()
    print(box_title("SESSION TIMELINE — SGT UTC+8", C.BLUE))
    print(clr(f"\n  {sgt_str()}\n", C.GRAY))

    now = now_sgt()
    h, m = now.hour, now.minute
    now_mins = h * 60 + m

    def time_to_mins(t_str):
        # parse first time of range e.g. "9:30"
        t = t_str.split("–")[0].strip()
        period = ""
        if "AM" in t or "PM" in t:
            period = "AM" if "AM" in t else "PM"
            t = t.replace("AM","").replace("PM","").strip()
        parts = t.split(":")
        hh = int(parts[0])
        mm = int(parts[1]) if len(parts) > 1 else 0
        if period == "PM" and hh != 12:
            hh += 12
        return hh * 60 + mm

    for time_str, label, status, color, action in SESSION_TIMELINE:
        start_mins = time_to_mins(time_str)
        # Check if current
        is_now = abs(now_mins - start_mins) < 90

        status_colored = {
            "OBSERVE": clr(" OBSERVE ", C.PURPLE),
            "PREPARE": clr(" PREPARE ", C.BLUE),
            "ALERT":   clr("  ALERT  ", C.YELLOW),
            "ACTIVE":  clr(" ⚡ LIVE  ", C.GREEN, C.BOLD),
            "TRADE":   clr("  TRADE  ", C.GREEN),
            "MANAGE":  clr(" MANAGE  ", C.YELLOW),
            "AVOID":   clr(" ⚠ AVOID ", C.RED),
            "CLOSE":   clr("  CLOSE  ", C.PURPLE),
        }.get(status, status)

        now_marker = clr(" ◄ NOW", C.GREEN, C.BOLD) if is_now else ""
        print(f"  {clr(time_str.ljust(16), C.WHITE, C.BOLD)} {status_colored} {clr(label.ljust(18), color)}{now_marker}")
        print(f"  {clr(' ' * 16, '')}  {clr(action, C.GRAY)}\n")

    input(clr("  Press Enter to return...", C.GRAY))

# ─── CONFLUENCE CHECKLIST ──────────────────────────────────────────────────────
def show_confluence():
    clear()
    print(box_title("CONFLUENCE FRAMEWORK", C.GREEN))

    print(section("TIER 1 — MANDATORY  (all 3 required)", C.GREEN))
    for name, desc in CONFLUENCE_T1:
        print(f"  {clr('◆', C.GREEN)} {clr(name, C.WHITE, C.BOLD)}")
        print(f"    {clr(desc, C.GRAY)}\n")

    print(section("TIER 2 — STRONG CONFLUENCE  (need 2+ of 4)", C.BLUE))
    for name, desc in CONFLUENCE_T2:
        print(f"  {clr('◆', C.BLUE)} {clr(name, C.WHITE, C.BOLD)}")
        print(f"    {clr(desc, C.GRAY)}\n")

    print(section("TIER 3 — BONUS  (any adds confidence)", C.YELLOW))
    for name, desc in CONFLUENCE_T3:
        print(f"  {clr('◇', C.YELLOW)} {clr(name, C.WHITE, C.BOLD)}")
        print(f"    {clr(desc, C.GRAY)}\n")

    print(section("SKIP TRADE IF ANY OF THESE PRESENT", C.RED))
    for cond in SKIP_CONDITIONS:
        print(bullet(cond, C.RED, "✗"))
    print()

    input(clr("\n  Press Enter to return...", C.GRAY))

# ─── EXECUTION STEPS ───────────────────────────────────────────────────────────
def show_execution():
    clear()
    print(box_title("STEP-BY-STEP EXECUTION", C.CYAN))

    for i, (step, time_str, color, rules) in enumerate(EXECUTION_STEPS, 1):
        print(f"\n  {clr(f'[ STEP {i:02d} ]', C.BOLD, color)} {clr(step, C.WHITE, C.BOLD)}")
        print(f"  {clr('⏰ ' + time_str, C.GRAY)}")
        print(f"  {clr('─' * 50, color)}")
        for r in rules:
            print(bullet(r, C.GRAY))
        print()

    input(clr("  Press Enter to return...", C.GRAY))

# ─── INDEX ROTATION — LIVE DATA ───────────────────────────────────────────────
TICKERS = [
    ("NQ=F",  "NQ",  "Nasdaq 100",    "THE FAKEOUT ARTIST", C.YELLOW),
    ("ES=F",  "ES",  "S&P 500",       "THE BOSS",           C.BLUE),
    ("YM=F",  "YM",  "Dow Jones",     "THE BLUE CHIP VOTE", C.PURPLE),
    ("RTY=F", "RTY", "Russell 2000",  "THE SNITCH",         C.RED),
]

def fetch_live_quotes():
    """Fetch live % change for ES, NQ, YM, RTY via yfinance. Returns dict or None."""
    try:
        import yfinance as yf
        symbols = [t[0] for t in TICKERS]
        data = yf.download(symbols, period="1d", interval="1m",
                           group_by="ticker", progress=False, threads=True)
        quotes = {}
        for sym, short, *_ in TICKERS:
            try:
                df = data[sym]["Close"].dropna()
                if len(df) < 2:
                    raise ValueError("insufficient data")
                prev_close = float(data[sym]["Open"].dropna().iloc[0])
                last       = float(df.iloc[-1])
                pct        = ((last - prev_close) / prev_close) * 100
                quotes[short] = {"price": last, "pct": pct, "prev": prev_close}
            except Exception:
                quotes[short] = None
        return quotes
    except ImportError:
        return "NO_YFINANCE"
    except Exception:
        return None

def pct_arrow(pct):
    """Return coloured arrow + pct string."""
    if pct is None:
        return clr("  N/A  ", C.GRAY)
    arrow = "▲" if pct >= 0 else "▼"
    col   = C.GREEN if pct >= 0 else C.RED
    return clr(f"{arrow} {pct:+.2f}%", col, C.BOLD)

def pct_bar(pct, bar_width=20):
    """Mini bar showing magnitude."""
    if pct is None:
        return clr("─" * bar_width, C.GRAY)
    filled = min(bar_width, int(abs(pct) / 2.0 * bar_width))
    col    = C.GREEN if pct >= 0 else C.RED
    return clr("█" * filled, col) + clr("░" * (bar_width - filled), C.GRAY)

def classify_signal(quotes):
    """
    Classify the 4-index rotation into a trading signal.
    Returns (signal_str, color, detail_str)
    """
    if not quotes or quotes == "NO_YFINANCE":
        return None, None, None

    nq  = quotes.get("NQ",  {}) or {}
    es  = quotes.get("ES",  {}) or {}
    ym  = quotes.get("YM",  {}) or {}
    rty = quotes.get("RTY", {}) or {}

    def pct(d): return d.get("pct", 0) if d else 0
    def up(d, thresh=0.05):  return pct(d) >  thresh
    def dn(d, thresh=-0.05): return pct(d) <  thresh
    def flat(d, thresh=0.10): return abs(pct(d)) < thresh

    nq_p  = pct(nq);  es_p = pct(es)
    ym_p  = pct(ym);  rty_p = pct(rty)

    all_up   = all(up(q)  for q in [nq, es, ym, rty])
    all_dn   = all(dn(q)  for q in [nq, es, ym, rty])
    rty_lag  = up(nq) and up(es) and up(ym) and rty_p < nq_p - 0.15
    es_flat_nq_up = up(nq) and flat(es) and dn(rty)
    es_up_nq_dn   = dn(nq) and up(es)
    all_resist    = (abs(nq_p) < 0.05 and abs(es_p) < 0.05
                     and abs(ym_p) < 0.05 and abs(rty_p) < 0.05)
    strong_long   = all_up   and nq_p > 0.3
    strong_short  = all_dn   and nq_p < -0.3

    if strong_long:
        return ("STRONG LONG",  C.GREEN,
                f"All 4 aligned up. Full size long — trail to TP3.")
    elif strong_short:
        return ("STRONG SHORT", C.RED,
                f"All 4 aligned down. Full size short — trail to TP3.")
    elif all_up:
        return ("LONG",         C.GREEN,
                f"All 4 green. Long with standard size.")
    elif all_dn:
        return ("SHORT",        C.RED,
                f"All 4 red. Short with standard size.")
    elif rty_lag:
        return ("WEAK LONG",    C.YELLOW,
                f"RTY lagging ({rty_p:+.2f}% vs NQ {nq_p:+.2f}%). TP1 only — move BE fast.")
    elif es_flat_nq_up:
        return ("SKIP",         C.RED,
                f"NQ up but ES flat & RTY down. Dangerous divergence — sit out.")
    elif es_up_nq_dn:
        return ("SKIP SHORT",   C.RED,
                f"NQ down but ES still up. Short not confirmed — do not short.")
    elif all_resist:
        return ("FADE",         C.PURPLE,
                f"All 4 near flat at resistance. Watch for reversal ORB setup.")
    elif up(nq) and not up(es):
        return ("CAUTION LONG", C.YELLOW,
                f"NQ up but ES not confirming ({es_p:+.2f}%). Reduce size or TP1 only.")
    elif dn(nq) and not dn(es):
        return ("CAUTION SHORT",C.YELLOW,
                f"NQ down but ES not confirming ({es_p:+.2f}%). Reduce size or TP1 only.")
    else:
        return ("NEUTRAL",      C.GRAY,
                f"Mixed signals. Wait for clearer alignment before entering.")

def show_indices():
    clear()
    print(box_title("INDEX ROTATION — LIVE DATA", C.CYAN))
    print(clr(f"  {sgt_str()}\n", C.GRAY))

    # ── Fetch live data ──────────────────────────────────────────────────────────
    print(clr("  Fetching live quotes...", C.GRAY), end="", flush=True)
    quotes = fetch_live_quotes()
    print("\r" + " " * 40 + "\r", end="")  # clear fetching line

    w = width()

    if quotes == "NO_YFINANCE":
        print(clr("""
  ⚠  yfinance not installed.
  Run:  pip install yfinance

  Install it once and live data will auto-load here every time.
""", C.YELLOW))
        live_ok = False
    elif quotes is None:
        print(clr("""
  ⚠  Could not fetch live data (no internet / market closed).
  Showing static reference data.
""", C.RED))
        live_ok = False
    else:
        live_ok = True

    # ── Live scoreboard ──────────────────────────────────────────────────────────
    if live_ok:
        print(section("LIVE SCOREBOARD", C.GREEN))
        print(f"  {'INDEX'.ljust(8)} {'NAME'.ljust(16)} {'PRICE'.ljust(12)} "
              f"{'CHANGE'.ljust(14)} {'MAGNITUDE'.ljust(22)} ROLE")
        print(f"  {clr('─'*(w-2), C.GRAY)}")

        roles_map = {
            "NQ":  ("THE FAKEOUT ARTIST", C.YELLOW),
            "ES":  ("THE BOSS",           C.BLUE),
            "YM":  ("THE BLUE CHIP VOTE", C.PURPLE),
            "RTY": ("THE SNITCH",         C.RED),
        }

        for sym, short, name, role, rcol in TICKERS:
            q = quotes.get(short)
            if q:
                price_s = f"${q['price']:,.1f}"
                pct_s   = pct_arrow(q['pct'])
                bar_s   = pct_bar(q['pct'])
            else:
                price_s = clr("N/A", C.GRAY)
                pct_s   = clr("  N/A  ", C.GRAY)
                bar_s   = clr("─" * 20, C.GRAY)

            role_lbl, role_col = roles_map[short]
            print(f"  {clr(short.ljust(8), C.WHITE, C.BOLD)}"
                  f"{clr(name.ljust(16), C.GRAY)}"
                  f"{price_s.ljust(12)}  "
                  f"{pct_s}  "
                  f"{bar_s}  "
                  f"{clr(role_lbl, role_col)}")
        print()

        # ── Auto signal ─────────────────────────────────────────────────────────
        signal, sig_col, detail = classify_signal(quotes)
        print(f"  {clr('─'*(w-2), C.GRAY)}")
        print(f"  AUTO SIGNAL  →  ", end="")
        if signal:
            bx = f"[ {signal} ]"
            print(clr(bx, C.BOLD, sig_col))
            print(f"  {clr(detail, sig_col)}")
        else:
            print(clr("[ UNKNOWN ]", C.GRAY))

        # ── Divergence alerts ────────────────────────────────────────────────────
        nq_q  = quotes.get("NQ") or {}
        es_q  = quotes.get("ES") or {}
        rty_q = quotes.get("RTY") or {}
        ym_q  = quotes.get("YM") or {}

        def p(d): return d.get("pct", 0) if d else 0

        alerts = []
        if abs(p(nq_q) - p(es_q)) > 0.3:
            alerts.append(f"⚡ NQ/ES divergence: NQ {p(nq_q):+.2f}% vs ES {p(es_q):+.2f}% — high fakeout risk")
        if p(nq_q) > 0.1 and p(rty_q) < -0.1:
            alerts.append(f"⚡ RTY NEGATIVE while NQ positive — DO NOT go long NQ")
        if p(nq_q) > 0 and p(es_q) > 0 and p(rty_q) < p(nq_q) - 0.2:
            alerts.append(f"⚡ RTY lagging significantly — weak rally, TP1 only if long")
        if abs(p(nq_q)) > 1.5:
            alerts.append(f"⚡ EXTREME NQ move ({p(nq_q):+.2f}%) — ATR elevated, size down to 0.5%")

        if alerts:
            print()
            print(f"  {clr('DIVERGENCE ALERTS', C.RED, C.BOLD)}")
            for a in alerts:
                print(f"  {clr(a, C.RED)}")
        print()

    # ── Static role reference (always shown) ─────────────────────────────────────
    print(section("INDEX ROLES REFERENCE", C.CYAN))
    roles_ref = [
        ("ES — S&P 500",  "THE BOSS",           C.BLUE,
         "If ES ain't confirming, be skeptical. ES leads real institutional moves."),
        ("RTY — Russell", "THE SNITCH",          C.RED,
         "Small caps = real risk appetite. RTY lagging = weak rally. Do not trail."),
        ("NQ — Nasdaq",   "THE FAKEOUT ARTIST",  C.YELLOW,
         "Big flashy moves but fakes if ES + RTY don't back it. Your instrument."),
        ("YM — Dow",      "THE BLUE CHIP VOTE",  C.PURPLE,
         "YM agreement = broad market strength. Divergence = sector-only move."),
    ]
    for name, role, color, desc in roles_ref:
        print(f"  {clr(name.ljust(18), C.WHITE, C.BOLD)} {clr(role, color)}")
        print(f"  {clr(desc, C.GRAY)}\n")

    # ── Decision table ────────────────────────────────────────────────────────────
    print(section("QUICK DECISION TABLE", C.BLUE))
    for scenario, action, sig in INDEX_DECISIONS:
        print(f"  {clr(scenario.ljust(26), C.WHITE)} {sig}  {clr(action, C.GRAY)}")
    print()

    print(clr(f"  Data via yfinance · Refresh: re-open this menu · {sgt_str()}", C.GRAY))
    input(clr("\n  Press Enter to return...", C.GRAY))

# ─── EXIT COMPARISON ───────────────────────────────────────────────────────────
def show_bar(pts, max_pts, width=30):
    filled = int(abs(pts) / max_pts * width)
    color  = C.GREEN if pts >= 0 else C.RED
    bar    = "█" * filled + "░" * (width - filled)
    return clr(bar, color)

def show_exit_comparison():
    while True:
        clear()
        print(box_title("EXIT STRATEGY COMPARISON", C.YELLOW))
        print(clr("\n  [1] Side-by-Side Stats    [2] Method A Monthly    [3] Method B Monthly    [0] Back\n", C.GRAY))
        choice = input(clr("  Select: ", C.WHITE)).strip()

        if choice == "0":
            break

        elif choice == "1":
            clear()
            print(box_title("SIDE-BY-SIDE COMPARISON", C.YELLOW))
            ma = EXIT_METHODS["A"]
            mb = EXIT_METHODS["B"]
            print(f"\n  {'METRIC'.ljust(18)} {clr('METHOD A  (20pt + BE)'.ljust(26), C.BLUE)} {clr('METHOD B  (Key Zones)', C.YELLOW)}")
            print(f"  {'-'*65}")
            for (ka, va), (kb, vb) in zip(ma["stats"], mb["stats"]):
                print(f"  {clr(ka.ljust(18), C.GRAY)} {clr(va.ljust(26), C.BLUE)} {clr(vb, C.YELLOW)}")
            print()
            print(section("PROS / CONS", C.GREEN))
            max_rows = max(len(ma["pros"]) + len(ma["cons"]), len(mb["pros"]) + len(mb["cons"]))
            print(f"  {clr('METHOD A'.ljust(38), C.BLUE)} {clr('METHOD B', C.YELLOW)}")
            for p in ma["pros"]:
                print(f"  {clr('+ ' + p[:35], C.GREEN)}")
            for c in ma["cons"]:
                print(f"  {clr('− ' + c[:35], C.RED)}")
            print()
            print(clr("""
  ┌─────────────────────────────────────────────────────────┐
  │  VERDICT                                                 │
  │  Building consistency?      → USE METHOD A              │
  │  Clear HTF bias trend day?  → USE METHOD B              │
  │  Mixed/unclear bias day?    → USE METHOD A              │
  │  < 1 year experience?       → METHOD A ONLY             │
  └─────────────────────────────────────────────────────────┘
""", C.CYAN))
            input(clr("  Press Enter...", C.GRAY))

        elif choice in ("2", "3"):
            key = "A" if choice == "2" else "B"
            m   = EXIT_METHODS[key]
            clear()
            print(box_title(m["name"].upper(), C.BLUE if key == "A" else C.YELLOW))
            print(clr(f"\n  {m['desc']}\n", C.GRAY))

            color  = m["color"]
            months = m["monthly"]
            total  = sum(r[1] for r in months)
            wins   = sum(r[2] for r in months)
            losses = sum(r[3] for r in months)
            worst  = min(r[1] for r in months)
            max_pts= max(abs(r[1]) for r in months)

            print(f"  {'MONTH'.ljust(8)} {'PTS':>6}  {'BAR'.ljust(33)} W/L")
            print(f"  {'-'*60}")
            for (month, pts, w, l) in months:
                sign = "+" if pts >= 0 else ""
                bar  = show_bar(pts, max_pts)
                print(f"  {clr(month.ljust(8), C.WHITE)} {clr(f'{sign}{pts:>4}', C.GREEN if pts>=0 else C.RED)}  {bar} {clr(f'W{w}/L{l}', C.GRAY)}")

            print(f"\n  {clr('─'*60, C.GRAY)}")
            sign = "+" if total >= 0 else ""
            print(f"  12M TOTAL: {clr(f'{sign}{total} pts', C.GREEN if total>=0 else C.RED, C.BOLD)}")
            print(f"  WINS: {clr(wins, C.GREEN)}   LOSSES: {clr(losses, C.RED)}   WORST MONTH: {clr(worst, C.RED)}\n")
            input(clr("  Press Enter...", C.GRAY))

# ─── INTERACTIVE CHECKLIST ─────────────────────────────────────────────────────
def run_checklist():
    data = load_checklist()
    checked = data.get("checked", {})

    section_idx = 0
    while section_idx < len(CHECKLIST_SECTIONS):
        clear()
        print(box_title("DAILY PRE-TRADE CHECKLIST", C.GREEN))
        print(clr(f"\n  {sgt_str()}", C.GRAY))

        # Progress
        total_items = sum(len(s[2]) for s in CHECKLIST_SECTIONS)
        done_items  = len([v for v in checked.values() if v])
        pct = int(done_items / total_items * 100) if total_items else 0
        bar_filled = int(pct / 100 * 40)
        bar = clr("█" * bar_filled, C.GREEN) + clr("░" * (40 - bar_filled), C.GRAY)
        print(f"\n  Progress: {bar} {clr(f'{done_items}/{total_items}  ({pct}%)', C.GREEN)}\n")

        sec_title, sec_color, items = CHECKLIST_SECTIONS[section_idx]
        print(f"  {clr(f'[ {section_idx+1}/{len(CHECKLIST_SECTIONS)} ]', C.BOLD, sec_color)} {clr(sec_title, C.WHITE, C.BOLD)}\n")

        for ii, item in enumerate(items):
            k    = f"{section_idx}-{ii}"
            done = checked.get(k, False)
            box  = clr("▣", C.GREEN) if done else clr("□", C.GRAY)
            num  = clr(f"{ii+1:2}.", C.GRAY)
            text = clr(item, C.GREEN if done else C.WHITE)
            print(f"  {num} {box} {text}")

        print(f"\n  {clr('─'*50, C.GRAY)}")
        print(clr("  Enter item # to toggle  |  n=next  |  p=prev  |  r=reset  |  q=quit", C.GRAY))
        cmd = input(clr("\n  > ", C.WHITE)).strip().lower()

        if cmd == "q":
            break
        elif cmd == "n":
            section_idx = min(section_idx + 1, len(CHECKLIST_SECTIONS) - 1)
        elif cmd == "p":
            section_idx = max(section_idx - 1, 0)
        elif cmd == "r":
            confirm = input(clr("  Reset all? (y/n): ", C.RED)).strip().lower()
            if confirm == "y":
                checked = {}
        elif cmd.isdigit():
            ii = int(cmd) - 1
            if 0 <= ii < len(CHECKLIST_SECTIONS[section_idx][2]):
                k = f"{section_idx}-{ii}"
                checked[k] = not checked.get(k, False)

        data["checked"] = checked
        save_checklist(data)

    # Final summary
    clear()
    total_items = sum(len(s[2]) for s in CHECKLIST_SECTIONS)
    done_items  = len([v for v in checked.values() if v])
    all_done    = done_items == total_items

    if all_done:
        print(box_title("✓ ALL CHECKS COMPLETE — READY TO TRADE", C.GREEN))
    else:
        remaining = total_items - done_items
        print(box_title(f"⚠  {remaining} ITEMS REMAINING", C.YELLOW))

    print(f"\n  {clr(f'{done_items}/{total_items} items completed', C.WHITE)}\n")
    input(clr("  Press Enter to return...", C.GRAY))

# ─── PROP ACCOUNT SIZING ───────────────────────────────────────────────────────
def run_prop_sizing():
    clear()
    print(box_title("PROP ACCOUNT — CONTRACT SIZING", C.CYAN))
    print(clr(f"\n  {sgt_str()}\n", C.GRAY))
    print(clr("  $50K prop · MNQ · Method A ORB · 1 vs 2 contracts\n", C.GRAY))

    # ── Inputs ──────────────────────────────────────────────────────────────────
    print(section("ACCOUNT PARAMETERS", C.CYAN))
    try:
        account    = float(input(clr("  Account size (default 50000): ", C.WHITE)).strip() or "50000")
        daily_loss = float(input(clr("  Max daily loss limit (default 2000): ", C.WHITE)).strip() or "2000")
        profit_tgt = float(input(clr("  Profit target $ (default 3000): ", C.WHITE)).strip() or "3000")
        or_high    = float(input(clr("  Today's OR High (or 0 to use avg): ", C.WHITE)).strip() or "0")
        or_low     = float(input(clr("  Today's OR Low  (or 0 to use avg): ", C.WHITE)).strip() or "0")
    except (ValueError, EOFError):
        print(clr("\n  Invalid input.", C.RED))
        input("\n  Press Enter...")
        return

    # ── Derived values ──────────────────────────────────────────────────────────
    if or_high > 0 and or_low > 0:
        or_width = or_high - or_low
        using_live = True
    else:
        or_width   = 150.0   # historical avg
        using_live = False

    pts_per_dollar_mnq = 2.0   # $2 per point per MNQ contract
    pts_per_dollar_nq  = 20.0  # $20 per point per NQ contract
    margin_mnq         = 170   # approx intraday margin per MNQ

    # ── OR width assessment ──────────────────────────────────────────────────────
    if or_width < 50:
        or_label = clr(f"{or_width:.0f} pts  ✗ NO TRADE — below 50pt minimum", C.RED, C.BOLD)
        recommended_contracts = 0
    elif or_width <= 200:
        or_label = clr(f"{or_width:.0f} pts  ✓ VALID — trade with 2 contracts", C.GREEN)
        recommended_contracts = 2
    else:
        or_label = clr(f"{or_width:.0f} pts  ✗ NO TRADE — exceeds 200pt maximum", C.RED, C.BOLD)
        recommended_contracts = 0

    # ── Per-contract calculations ────────────────────────────────────────────────
    def calc_contract(n, method):
        sl_loss      = or_width * pts_per_dollar_mnq * n
        sl_pct       = (sl_loss / account) * 100
        # Method A: 2 contracts — close 1 at +20pts, trail 1 to 100% OR width
        # Runner MUST target 100% OR to achieve positive EV at 2 contracts
        # (50% OR runner = negative EV; 100% OR runner = strongly positive EV)
        if method == "A" and n >= 2:
            partial_win  = 20 * pts_per_dollar_mnq              # 1 contract at +20pts
            runner_win   = or_width * pts_per_dollar_mnq         # 1 contract to 100% OR
            avg_win      = partial_win + runner_win
        elif method == "B_tp2":
            # Single exit at 50% OR width
            avg_win      = (or_width * 0.5) * pts_per_dollar_mnq * n
        elif method == "B_tp1":
            # Single exit at +20pts
            avg_win      = 20 * pts_per_dollar_mnq * n
        else:
            avg_win      = (or_width * 0.5) * pts_per_dollar_mnq * n

        ev           = (0.7456 * avg_win) - (0.2544 * sl_loss)
        trades_need  = profit_tgt / ev if ev > 0 else float('inf')
        days_need    = trades_need  # 1 trade/day
        max_losses   = daily_loss / sl_loss if sl_loss > 0 else 0
        trades_2r    = (or_width * pts_per_dollar_mnq * n * 2)
        trades_3r    = (or_width * pts_per_dollar_mnq * n * 3)
        return {
            "sl_loss": sl_loss, "sl_pct": sl_pct,
            "avg_win": avg_win, "ev": ev,
            "trades_need": trades_need, "days_need": days_need,
            "max_losses": max_losses,
            "2r": trades_2r, "3r": trades_3r,
        }

    c1_A   = calc_contract(1, "B_tp2")   # 1 contract forced single exit
    c1_tp1 = calc_contract(1, "B_tp1")   # 1 contract TP1 only
    c2_A   = calc_contract(2, "A")       # 2 contracts Method A partials

    # ── Display ──────────────────────────────────────────────────────────────────
    w = width()
    orb_src = f"Live OR: {or_high} / {or_low}" if using_live else "Using avg OR width: 150pts"
    print(f"\n  {clr(orb_src, C.GRAY)}   OR Width: {or_label}")

    # ── Header table ─────────────────────────────────────────────────────────────
    print(f"\n  {clr('─'*w, C.GRAY)}")
    print(f"  {clr('METRIC'.ljust(28), C.GRAY)} "
          f"{clr('1 CONTRACT'.ljust(20), C.BLUE)} "
          f"{clr('1 CONTRACT'.ljust(20), C.YELLOW)} "
          f"{clr('2 CONTRACTS', C.GREEN)}")
    print(f"  {clr(''.ljust(28), C.GRAY)} "
          f"{clr('(exit at 50% OR)'.ljust(20), C.BLUE)} "
          f"{clr('(exit at +20pts)'.ljust(20), C.YELLOW)} "
          f"{clr('(Method A partials)', C.GREEN)}")
    print(f"  {clr('─'*w, C.GRAY)}")

    rows = [
        ("$ per point",
         f"$2.00", f"$2.00", f"$4.00"),
        ("SL loss (full stop)",
         f"−${c1_A['sl_loss']:,.0f}  ({c1_A['sl_pct']:.1f}%)",
         f"−${c1_tp1['sl_loss']:,.0f}  ({c1_tp1['sl_pct']:.1f}%)",
         f"−${c2_A['sl_loss']:,.0f}  ({c2_A['sl_pct']:.1f}%)"),
        ("Avg winner $",
         f"+${c1_A['avg_win']:,.0f}", f"+${c1_tp1['avg_win']:,.0f}", f"+${c2_A['avg_win']:,.0f}"),
        ("EV per trade",
         (clr(f"+${c1_A['ev']:,.2f}", C.GREEN) if c1_A['ev']>0 else clr(f"−${abs(c1_A['ev']):,.2f}", C.RED)),
         (clr(f"+${c1_tp1['ev']:,.2f}", C.GREEN) if c1_tp1['ev']>0 else clr(f"−${abs(c1_tp1['ev']):,.2f}", C.RED)),
         (clr(f"+${c2_A['ev']:,.2f}", C.GREEN) if c2_A['ev']>0 else clr(f"−${abs(c2_A['ev']):,.2f}", C.RED))),
        ("Losses before daily limit",
         f"{c1_A['max_losses']:.1f}x", f"{c1_tp1['max_losses']:.1f}x", f"{c2_A['max_losses']:.1f}x"),
        (f"Trades to ${profit_tgt:,.0f} target",
         (f"~{c1_A['trades_need']:.0f} trades" if c1_A['ev']>0 else clr("NEGATIVE EV ❌", C.RED)),
         (f"~{c1_tp1['trades_need']:.0f} trades" if c1_tp1['ev']>0 else clr("NEGATIVE EV ❌", C.RED)),
         (f"~{c2_A['trades_need']:.0f} trades" if c2_A['ev']>0 else clr("NEGATIVE EV ❌", C.RED))),
        (f"Days to ${profit_tgt:,.0f} (1/day)",
         (f"~{c1_A['days_need']:.0f} days  (~{c1_A['days_need']/21:.1f}mo)" if c1_A['ev']>0 else "N/A"),
         (f"~{c1_tp1['days_need']:.0f} days  (~{c1_tp1['days_need']/21:.1f}mo)" if c1_tp1['ev']>0 else "N/A"),
         (f"~{c2_A['days_need']:.0f} days  (~{c2_A['days_need']/21:.1f}mo)" if c2_A['ev']>0 else "N/A")),
        ("Partials possible?",
         clr("✗ No — 1 unit", C.RED),
         clr("✗ No — 1 unit", C.RED),
         clr("✓ Yes — 2 units", C.GREEN)),
        ("Method A compatible?",
         clr("✗ Not fully", C.RED),
         clr("✗ No", C.RED),
         clr("✓ Yes", C.GREEN)),
    ]

    for label, v1, v2, v3 in rows:
        print(f"  {clr(label.ljust(28), C.GRAY)} {str(v1).ljust(30)} {str(v2).ljust(30)} {v3}")

    print(f"  {clr('─'*w, C.GRAY)}")

    # ── OR width sizing rule ─────────────────────────────────────────────────────
    print(section("CONTRACT SIZING RULE  (based on OR width)", C.CYAN))
    sizing_rules = [
        ("< 50 pts",      "NO TRADE",        "Too narrow — choppy, no momentum, stay out",  C.RED),
        ("50 – 200 pts",  "2 MNQ contracts", "✓ VALID ZONE — run Method A partials",        C.GREEN),
        ("> 200 pts",     "NO TRADE",        "Too wide — unpredictable, stay out",           C.RED),
    ]
    print(f"  {'OR WIDTH'.ljust(16)} {'CONTRACTS'.ljust(18)} REASON")
    print(f"  {'─'*55}")
    for rng, cts, reason, col in sizing_rules:
        marker = clr("▶ ", C.GREEN, C.BOLD) if (
            (or_width < 50 and rng == "< 50 pts") or
            (50 <= or_width <= 200 and "50" in rng) or
            (or_width > 200 and "> 200" in rng)
        ) else "  "
        print(f"  {marker}{clr(rng.ljust(14), col)} {clr(cts.ljust(18), C.WHITE, C.BOLD)} {clr(reason, C.GRAY)}")

    # ── EV breakdown ─────────────────────────────────────────────────────────────
    print(section("WHY 1 CONTRACT + 20PT TARGET = NEGATIVE EV", C.RED))
    print(clr(f"""
  With 1 MNQ contract and OR width ~{or_width:.0f}pts:

  Pure +20pt exit:
    Win:  +$40/trade  (20pts × $2)
    Loss: −${or_width*2:.0f}/trade  ({or_width:.0f}pts × $2)
    EV:   (0.7456 × $40) − (0.2544 × ${or_width*2:.0f})
        = ${0.7456*40:.2f} − ${0.2544*or_width*2:.2f}
        = {"+" if c1_tp1['ev']>=0 else ""}${c1_tp1['ev']:.2f}/trade  {'✓' if c1_tp1['ev']>0 else '❌ LOSING STRATEGY'}

  The reward ($40) is too small vs risk (${or_width*2:.0f}).
  Method A REQUIRES partials → minimum 2 contracts.
""", C.GRAY))

    # ── Recommended path ─────────────────────────────────────────────────────────
    print(section("RECOMMENDED PATH TO $" + f"{profit_tgt:,.0f}", C.GREEN))

    if recommended_contracts == 2:
        path_color = C.GREEN
        path_msg = [
            f"✓ OR width {or_width:.0f}pts — VALID ZONE (50–200pts). Trade is ON.",
            f"  Trade 2 MNQ — Method A partials enabled",
            f"  Close 1 contract at +20pts → move SL to breakeven",
            f"  Run remaining 1 contract to 100% OR width ({or_width:.0f}pts)",
            f"  Expected EV: +${c2_A['ev']:,.2f}/trade",
            f"  Path to ${profit_tgt:,.0f}: ~{c2_A['days_need']:.0f} trading days (~{c2_A['days_need']/21:.1f} months)",
        ]
    else:
        path_color = C.RED
        too_narrow = or_width < 50
        path_msg = [
            f"✗ OR width {or_width:.0f}pts — OUTSIDE VALID RANGE (50–200pts)",
            f"  {'Too narrow — choppy, no directional momentum' if too_narrow else 'Too wide — stop size is unquantifiable, EV breaks down'}",
            f"  RULE: DO NOT TRADE. No exceptions.",
            f"  No sizing down. No single contract. No discretion.",
            f"  Close the platform and wait for tomorrow.",
        ]

    for line in path_msg:
        print(f"  {clr(line, path_color)}")

    # ── Prop daily limit warning ──────────────────────────────────────────────────
    print(section("PROP DAILY LIMIT SAFEGUARD", C.RED))
    loss_2c = c2_A['sl_loss']
    hits_to_breach = daily_loss / loss_2c
    print(f"  Daily loss limit:      ${daily_loss:,.0f}")
    print(f"  2-contract SL hit:     −${loss_2c:,.0f}/trade")
    print(f"  Losses to breach limit: {hits_to_breach:.1f}x")
    print(f"  {clr('→ With 1 trade/day rule: IMPOSSIBLE to breach in single session', C.GREEN)}")
    print(f"  {clr('→ Never add to a losing trade — this is your only protection', C.YELLOW)}")
    print(f"  {clr('→ After stop-out: close platform. No re-entry today.', C.RED)}")

    print(f"\n  {clr('─'*w, C.GRAY)}")
    input(clr("\n  Press Enter to return to menu...", C.GRAY))

# ─── TRADE JOURNAL ─────────────────────────────────────────────────────────────
# Storage: ~/.nq_journal/
#   trades.json       — master database of all trades
#   exports/          — auto-generated .md files per trade + monthly summaries

JOURNAL_DIR  = Path.home() / ".nq_journal"
TRADES_FILE  = JOURNAL_DIR / "trades.json"
EXPORTS_DIR  = JOURNAL_DIR / "exports"

def journal_init():
    JOURNAL_DIR.mkdir(exist_ok=True)
    EXPORTS_DIR.mkdir(exist_ok=True)
    if not TRADES_FILE.exists():
        TRADES_FILE.write_text(json.dumps({"trades": [], "version": "1.0"}, indent=2))

def journal_load():
    journal_init()
    return json.loads(TRADES_FILE.read_text())

def journal_save(data):
    TRADES_FILE.write_text(json.dumps(data, indent=2))

def journal_next_id(data):
    if not data["trades"]:
        return "TRD-001"
    last = data["trades"][-1]["id"]
    num  = int(last.split("-")[1]) + 1
    return f"TRD-{num:03d}"

def ask(prompt, default=None, validator=None, color=C.WHITE):
    """Prompt with optional default and validator."""
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(clr(f"  {prompt}{suffix}: ", color)).strip()
        val = raw if raw else (str(default) if default is not None else "")
        if not val:
            print(clr("  Required field.", C.RED))
            continue
        if validator:
            result = validator(val)
            if result is not True:
                print(clr(f"  {result}", C.RED))
                continue
        return val

def vfloat(v):
    try:
        float(v); return True
    except:
        return "Must be a number."

def vchoice(*choices):
    def _v(v):
        if v.upper() in [c.upper() for c in choices]:
            return True
        return f"Must be one of: {', '.join(choices)}"
    return _v

def grade_trade(trade):
    """Auto-grade the trade based on rule adherence."""
    score = 100
    deductions = []
    bonuses    = []

    # Rule checks
    or_w = trade.get("or_width", 0)
    if not (50 <= or_w <= 200):
        score -= 30
        deductions.append(f"OR width {or_w}pts outside valid 50–200 range (−30)")

    if trade.get("entry_type") == "wick":
        score -= 20
        deductions.append("Entered on wick, not candle close (−20)")

    if trade.get("moved_sl_wider"):
        score -= 25
        deductions.append("Moved SL wider during trade (−25)")

    if trade.get("followed_checklist") == "Y":
        bonuses.append("Pre-trade checklist completed (+5)")
        score += 5

    if trade.get("index_aligned") == "Y":
        bonuses.append("All 4 indices aligned at entry (+5)")
        score += 5

    if trade.get("partial_taken") == "Y":
        bonuses.append("Partial executed as planned (+5)")
        score += 5

    outcome = trade.get("outcome", "")
    if outcome == "BE":
        bonuses.append("Protected capital — stopped at breakeven (+5)")
        score += 5
    elif outcome == "WIN" and trade.get("hit_tp3") == "Y":
        bonuses.append("Runner hit TP3 (100% OR) — excellent patience (+10)")
        score += 10

    score = max(0, min(100, score))

    if score >= 90:   grade = ("A", C.GREEN)
    elif score >= 75: grade = ("B", C.CYAN)
    elif score >= 60: grade = ("C", C.YELLOW)
    elif score >= 40: grade = ("D", C.ORANGE if hasattr(C,"ORANGE") else C.RED)
    else:             grade = ("F", C.RED)

    return score, grade, deductions, bonuses

def export_trade_md(trade):
    """Write a single trade to a markdown file."""
    score, (letter, _), deductions, bonuses = grade_trade(trade)
    tid    = trade["id"]
    date   = trade["date"]
    fname  = EXPORTS_DIR / f"{date}_{tid}.md"

    outcome_emoji = {"WIN": "✅", "LOSS": "❌", "BE": "〰️", "SCRATCH": "➖"}.get(trade.get("outcome",""), "❓")
    direction_arrow = "🔺 LONG" if trade.get("direction","").upper() == "LONG" else "🔻 SHORT"

    pnl_pts = trade.get("pnl_pts", 0)
    pnl_usd = pnl_pts * 2 * trade.get("contracts", 2)
    pnl_sign = "+" if pnl_usd >= 0 else ""

    lines = [
        f"# Trade Journal — {tid}",
        f"",
        f"| Field | Value |",
        f"|-------|-------|",
        f"| **Date** | {date} |",
        f"| **Time (SGT)** | {trade.get('entry_time','—')} |",
        f"| **Direction** | {direction_arrow} |",
        f"| **Outcome** | {outcome_emoji} {trade.get('outcome','—')} |",
        f"| **Grade** | **{letter}** ({score}/100) |",
        f"",
        f"---",
        f"",
        f"## Opening Range",
        f"",
        f"| | Points |",
        f"|--|--|",
        f"| OR High | {trade.get('or_high','—')} |",
        f"| OR Low  | {trade.get('or_low','—')} |",
        f"| OR Width | **{trade.get('or_width','—')} pts** |",
        f"| Valid Zone (50–200)? | {'✅ Yes' if 50 <= trade.get('or_width',0) <= 200 else '❌ No'} |",
        f"",
        f"---",
        f"",
        f"## Trade Levels",
        f"",
        f"| Level | Price | Hit? |",
        f"|-------|-------|------|",
        f"| Entry | {trade.get('entry_price','—')} | — |",
        f"| Stop Loss | {trade.get('sl_price','—')} | {'✅' if trade.get('outcome')=='LOSS' else '—'} |",
        f"| TP1 (25% OR / partial) | {trade.get('tp1_price','—')} | {'✅' if trade.get('partial_taken')=='Y' else '❌'} |",
        f"| TP2 (50% OR) | {trade.get('tp2_price','—')} | {'✅' if trade.get('hit_tp2')=='Y' else '❌'} |",
        f"| TP3 (100% OR) | {trade.get('tp3_price','—')} | {'✅' if trade.get('hit_tp3')=='Y' else '❌'} |",
        f"",
        f"---",
        f"",
        f"## Result",
        f"",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Contracts | {trade.get('contracts', 2)} MNQ |",
        f"| P&L (pts) | {pnl_sign}{pnl_pts} pts |",
        f"| P&L ($) | {pnl_sign}${abs(pnl_usd):,.0f} |",
        f"| R:R achieved | {trade.get('rr_achieved','—')} |",
        f"| Exit time | {trade.get('exit_time','—')} |",
        f"| Hold duration | {trade.get('hold_mins','—')} min |",
        f"",
        f"---",
        f"",
        f"## Confluence at Entry",
        f"",
        f"| Check | Status |",
        f"|-------|--------|",
        f"| Bias (H4/Daily) | {trade.get('bias','—')} |",
        f"| Asia session swept | {trade.get('asia_sweep','—')} |",
        f"| London direction | {trade.get('london_dir','—')} |",
        f"| NQ signal | {trade.get('nq_signal','—')} |",
        f"| ES confirming | {trade.get('es_confirm','—')} |",
        f"| RTY not lagging | {trade.get('rty_ok','—')} |",
        f"| Pre-trade checklist | {'✅' if trade.get('followed_checklist')=='Y' else '❌'} |",
        f"| All 4 indices aligned | {'✅' if trade.get('index_aligned')=='Y' else '❌'} |",
        f"",
        f"---",
        f"",
        f"## Trade Grade: {letter} ({score}/100)",
        f"",
    ]

    if deductions:
        lines.append("### ⬇ Deductions")
        for d in deductions:
            lines.append(f"- {d}")
        lines.append("")

    if bonuses:
        lines.append("### ⬆ Bonuses")
        for b in bonuses:
            lines.append(f"- {b}")
        lines.append("")

    lines += [
        f"---",
        f"",
        f"## Notes",
        f"",
        f"{trade.get('notes', '_No notes recorded._')}",
        f"",
        f"---",
        f"",
        f"*Generated by NQ Trading Plan · {now_sgt().strftime('%d %b %Y %H:%M SGT')}*",
    ]

    fname.write_text("\n".join(lines))
    return fname

def export_monthly_summary(data, year_month):
    """Write a monthly summary markdown."""
    trades = [t for t in data["trades"] if t["date"].startswith(year_month)]
    if not trades:
        return None

    fname  = EXPORTS_DIR / f"{year_month}_summary.md"
    wins   = [t for t in trades if t.get("outcome") == "WIN"]
    losses = [t for t in trades if t.get("outcome") == "LOSS"]
    bes    = [t for t in trades if t.get("outcome") == "BE"]
    total_pnl = sum(
        t.get("pnl_pts", 0) * 2 * t.get("contracts", 2)
        for t in trades
    )
    wr = len(wins) / len(trades) * 100 if trades else 0
    avg_grade = sum(grade_trade(t)[0] for t in trades) / len(trades) if trades else 0

    lines = [
        f"# Monthly Summary — {year_month}",
        f"",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total Trades | {len(trades)} |",
        f"| Wins | {len(wins)} ✅ |",
        f"| Losses | {len(losses)} ❌ |",
        f"| Breakeven | {len(bes)} 〰️ |",
        f"| Win Rate | {wr:.1f}% |",
        f"| Net P&L | {'+'if total_pnl>=0 else ''}${total_pnl:,.0f} |",
        f"| Avg Trade Grade | {avg_grade:.0f}/100 |",
        f"",
        f"---",
        f"",
        f"## Trade Log",
        f"",
        f"| ID | Date | Dir | OR Width | Entry | P&L $ | Grade | Outcome |",
        f"|----|------|-----|----------|-------|-------|-------|---------|",
    ]

    for t in trades:
        pnl  = t.get("pnl_pts", 0) * 2 * t.get("contracts", 2)
        sign = "+" if pnl >= 0 else ""
        sc, (lt, _), _, _ = grade_trade(t)
        emoji = {"WIN":"✅","LOSS":"❌","BE":"〰️","SCRATCH":"➖"}.get(t.get("outcome",""),"❓")
        lines.append(
            f"| {t['id']} | {t['date']} | {t.get('direction','—')[:5]} "
            f"| {t.get('or_width','—')}pts | {t.get('entry_price','—')} "
            f"| {sign}${abs(pnl):,.0f} | {lt} ({sc}) | {emoji} {t.get('outcome','—')} |"
        )

    lines += [
        f"",
        f"---",
        f"",
        f"## OR Width Distribution This Month",
        f"",
    ]

    or_buckets = {"50–80": 0, "80–120": 0, "120–160": 0, "160–200": 0, "Outside": 0}
    for t in trades:
        w = t.get("or_width", 0)
        if   w < 50  or w > 200: or_buckets["Outside"] += 1
        elif w <= 80:             or_buckets["50–80"]   += 1
        elif w <= 120:            or_buckets["80–120"]  += 1
        elif w <= 160:            or_buckets["120–160"] += 1
        else:                     or_buckets["160–200"] += 1

    for bucket, count in or_buckets.items():
        bar = "█" * count
        lines.append(f"| {bucket}pts | {bar} {count} |")

    lines += [
        f"",
        f"---",
        f"",
        f"*Generated by NQ Trading Plan · {now_sgt().strftime('%d %b %Y %H:%M SGT')}*",
    ]

    fname.write_text("\n".join(lines))
    return fname

# ── LOG NEW TRADE ──────────────────────────────────────────────────────────────
def journal_log_trade():
    clear()
    print(box_title("LOG NEW TRADE", C.GREEN))
    print(clr(f"\n  {sgt_str()}\n", C.GRAY))
    print(clr("  Fill in each field. Press Enter to accept default where shown.\n", C.GRAY))

    data = journal_load()

    try:
        # ── Date / time ──────────────────────────────────────────────────────────
        print(section("SESSION", C.CYAN))
        today = now_sgt().strftime("%Y-%m-%d")
        date  = ask("Date (YYYY-MM-DD)", today)
        entry_time = ask("Entry time SGT (e.g. 21:52)", "21:45")

        # ── Opening Range ────────────────────────────────────────────────────────
        print(section("OPENING RANGE", C.YELLOW))
        or_high = float(ask("OR High", validator=vfloat, color=C.WHITE))
        or_low  = float(ask("OR Low",  validator=vfloat, color=C.WHITE))
        or_width = round(or_high - or_low, 1)

        if not (50 <= or_width <= 200):
            print(clr(f"\n  ⚠  OR width {or_width}pts is OUTSIDE 50–200pt valid zone.", C.RED, C.BOLD))
            print(clr("  This trade will be logged and graded accordingly.\n", C.YELLOW))

        # ── Trade details ────────────────────────────────────────────────────────
        print(section("TRADE DETAILS", C.GREEN))
        direction   = ask("Direction (LONG/SHORT)", validator=vchoice("LONG","SHORT","long","short")).upper()
        entry_price = float(ask("Entry price", validator=vfloat))
        sl_price    = float(ask("SL price",    validator=vfloat))
        contracts   = int(ask("Contracts (MNQ)", "2"))

        # Auto-calculate TP levels
        sl_dist  = abs(entry_price - sl_price)
        if direction == "LONG":
            tp1 = round(entry_price + (or_width * 0.25), 1)
            tp2 = round(entry_price + (or_width * 0.50), 1)
            tp3 = round(entry_price + or_width, 1)
        else:
            tp1 = round(entry_price - (or_width * 0.25), 1)
            tp2 = round(entry_price - (or_width * 0.50), 1)
            tp3 = round(entry_price - or_width, 1)

        print(clr(f"\n  Auto-calculated levels:", C.GRAY))
        print(clr(f"  TP1 (25% OR / partial) : {tp1}", C.GREEN))
        print(clr(f"  TP2 (50% OR)           : {tp2}", C.GREEN))
        print(clr(f"  TP3 (100% OR)          : {tp3}", C.GREEN))
        print()

        tp1_price = float(ask("TP1 price (confirm or override)", str(tp1), vfloat))
        tp2_price = float(ask("TP2 price (confirm or override)", str(tp2), vfloat))
        tp3_price = float(ask("TP3 price (confirm or override)", str(tp3), vfloat))

        # ── Outcome ──────────────────────────────────────────────────────────────
        print(section("OUTCOME", C.PURPLE))
        outcome     = ask("Outcome (WIN/LOSS/BE/SCRATCH)", validator=vchoice("WIN","LOSS","BE","SCRATCH","win","loss","be","scratch")).upper()
        exit_price  = float(ask("Exit price",  validator=vfloat))
        exit_time   = ask("Exit time SGT (e.g. 22:34)", "—")
        partial_taken = ask("Partial close taken at TP1? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        hit_tp2     = ask("TP2 hit? (Y/N)", "N", vchoice("Y","N","y","n")).upper()
        hit_tp3     = ask("TP3 hit? (Y/N)", "N", vchoice("Y","N","y","n")).upper()

        # P&L calculation
        if direction == "LONG":
            pnl_pts = round(exit_price - entry_price, 1)
        else:
            pnl_pts = round(entry_price - exit_price, 1)

        if partial_taken == "Y" and outcome in ("WIN","BE"):
            # Partial + runner model: 1 contract at TP1, 1 at exit
            partial_pts = tp1_price - entry_price if direction=="LONG" else entry_price - tp1_price
            runner_pts  = exit_price - entry_price if direction=="LONG" else entry_price - exit_price
            pnl_pts     = round((partial_pts + runner_pts) / 2, 1)  # blended per contract

        pnl_usd = round(pnl_pts * 2 * contracts, 2)
        rr = round(pnl_pts / sl_dist, 2) if sl_dist else 0

        print(clr(f"\n  P&L: {'+' if pnl_usd >= 0 else ''}{pnl_usd:,.0f} USD  ({'+' if pnl_pts >= 0 else ''}{pnl_pts} pts)  |  R:R {'+' if rr>=0 else ''}{rr}", C.GREEN if pnl_usd >= 0 else C.RED))

        # ── Confluence ───────────────────────────────────────────────────────────
        print(section("CONFLUENCE REVIEW", C.BLUE))
        bias        = ask("HTF Bias at entry (BULL/BEAR/NEUTRAL)", "BULL", vchoice("BULL","BEAR","NEUTRAL","bull","bear","neutral")).upper()
        asia_sweep  = ask("Asia session swept (BUY-SIDE/SELL-SIDE/NONE)", "BUY-SIDE")
        london_dir  = ask("London direction (BULL/BEAR)", "BULL", vchoice("BULL","BEAR","bull","bear")).upper()
        nq_signal   = ask("NQ live signal (STRONG LONG/WEAK LONG/NEUTRAL/WEAK SHORT/STRONG SHORT)", "STRONG LONG")
        es_confirm  = ask("ES confirming? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        rty_ok      = ask("RTY not lagging? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        index_aligned = ask("All 4 indices aligned? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        followed_checklist = ask("Pre-trade checklist completed? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()

        # ── Rule adherence ───────────────────────────────────────────────────────
        print(section("RULE ADHERENCE", C.RED))
        entry_type  = ask("Entry on candle close or wick? (CLOSE/WICK)", "CLOSE", vchoice("CLOSE","WICK","close","wick")).upper()
        moved_sl_wider = ask("Did you move SL wider? (Y/N)", "N", vchoice("Y","N","y","n")).upper() == "Y"

        # Hold duration
        try:
            eh, em = [int(x) for x in entry_time.split(":")]
            xh, xm = [int(x) for x in exit_time.split(":")]
            hold_mins = (xh * 60 + xm) - (eh * 60 + em)
            if hold_mins < 0: hold_mins += 1440
        except:
            hold_mins = 0

        # ── Notes ────────────────────────────────────────────────────────────────
        print(section("NOTES", C.GRAY))
        print(clr("  Describe what happened — setup, emotions, mistakes, lessons.", C.GRAY))
        print(clr("  Enter a blank line when done.\n", C.GRAY))
        note_lines = []
        while True:
            line = input(clr("  > ", C.WHITE))
            if not line.strip():
                break
            note_lines.append(line)
        notes = "\n".join(note_lines) if note_lines else ""

        # ── Build trade object ───────────────────────────────────────────────────
        trade = {
            "id":                  journal_next_id(data),
            "date":                date,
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
            "tp3_price":           tp3_price,
            "exit_price":          exit_price,
            "contracts":           contracts,
            "outcome":             outcome,
            "partial_taken":       partial_taken,
            "hit_tp2":             hit_tp2,
            "hit_tp3":             hit_tp3,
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
            "followed_checklist":  followed_checklist,
            "entry_type":          entry_type,
            "moved_sl_wider":      moved_sl_wider,
            "notes":               notes,
            "logged_at":           now_sgt().strftime("%Y-%m-%d %H:%M SGT"),
        }

        # Grade and confirm
        score, (letter, grade_col), deductions, bonuses = grade_trade(trade)
        clear()
        print(box_title(f"TRADE SUMMARY — {trade['id']}", C.GREEN))
        print(f"\n  {clr('Date:', C.GRAY)} {date}   {clr('Direction:', C.GRAY)} {direction}   {clr('OR Width:', C.GRAY)} {or_width}pts")
        print(f"  {clr('Entry:', C.GRAY)} {entry_price}   {clr('Exit:', C.GRAY)} {exit_price}   {clr('Outcome:', C.GRAY)} {outcome}")
        print(f"  {clr('P&L:', C.GRAY)} {clr(f'+${pnl_usd:,.0f}' if pnl_usd>=0 else f'-${abs(pnl_usd):,.0f}', C.GREEN if pnl_usd>=0 else C.RED, C.BOLD)}")
        print(f"\n  {clr('Trade Grade:', C.GRAY)} {clr(f'{letter}  ({score}/100)', grade_col, C.BOLD)}")
        if deductions:
            for d in deductions: print(clr(f"    ▼ {d}", C.RED))
        if bonuses:
            for b in bonuses:    print(clr(f"    ▲ {b}", C.GREEN))

        print()
        confirm = ask("Save this trade? (Y/N)", "Y", vchoice("Y","N","y","n")).upper()
        if confirm == "Y":
            data["trades"].append(trade)
            journal_save(data)
            md_file = export_trade_md(trade)
            # Auto-update monthly summary
            ym = date[:7]
            export_monthly_summary(data, ym)
            print(clr(f"\n  ✓ Trade {trade['id']} saved.", C.GREEN, C.BOLD))
            print(clr(f"  ✓ Markdown: {md_file}", C.GRAY))
            print(clr(f"  ✓ Monthly summary updated: {EXPORTS_DIR}/{ym}_summary.md", C.GRAY))
        else:
            print(clr("\n  Trade discarded.", C.YELLOW))

    except (KeyboardInterrupt, EOFError):
        print(clr("\n\n  Cancelled.", C.YELLOW))

    input(clr("\n  Press Enter to return to menu...", C.GRAY))

# ── VIEW JOURNAL ───────────────────────────────────────────────────────────────
def journal_view():
    while True:
        clear()
        print(box_title("TRADE JOURNAL", C.CYAN))
        data   = journal_load()
        trades = data["trades"]
        print(clr(f"\n  {len(trades)} trades logged  ·  Journal: {TRADES_FILE}\n", C.GRAY))

        if not trades:
            print(clr("  No trades logged yet. Use option [1] to log your first trade.\n", C.YELLOW))
        else:
            # Stats bar
            wins   = [t for t in trades if t.get("outcome")=="WIN"]
            losses = [t for t in trades if t.get("outcome")=="LOSS"]
            bes    = [t for t in trades if t.get("outcome")=="BE"]
            total_usd = sum(t.get("pnl_usd",0) for t in trades)
            wr = len(wins)/len(trades)*100 if trades else 0
            sign = "+" if total_usd >= 0 else ""
            print(f"  {clr('W',C.GREEN,C.BOLD)} {len(wins)}   "
                  f"{clr('L',C.RED,C.BOLD)} {len(losses)}   "
                  f"{clr('BE',C.YELLOW,C.BOLD)} {len(bes)}   "
                  f"{clr('WR',C.CYAN,C.BOLD)} {wr:.1f}%   "
                  f"{clr('Net',C.GRAY)} {clr(f'{sign}${abs(total_usd):,.0f}', C.GREEN if total_usd>=0 else C.RED, C.BOLD)}\n")

            # Last 10 trades
            recent = trades[-10:]
            w = width()
            print(f"  {clr('─'*w, C.GRAY)}")
            print(f"  {clr('ID'.ljust(9), C.GRAY)}"
                  f"{clr('Date'.ljust(12), C.GRAY)}"
                  f"{clr('Dir'.ljust(7), C.GRAY)}"
                  f"{clr('OR'.ljust(8), C.GRAY)}"
                  f"{clr('Entry'.ljust(9), C.GRAY)}"
                  f"{clr('P&L $'.ljust(11), C.GRAY)}"
                  f"{clr('Grd'.ljust(6), C.GRAY)}"
                  f"{clr('Outcome', C.GRAY)}")
            print(f"  {clr('─'*w, C.GRAY)}")

            for t in recent:
                pnl    = t.get("pnl_usd", 0)
                sign   = "+" if pnl >= 0 else ""
                sc, (lt, gcol), _, _ = grade_trade(t)
                ocol   = C.GREEN if t.get("outcome")=="WIN" else C.RED if t.get("outcome")=="LOSS" else C.YELLOW
                emoji  = {"WIN":"✓","LOSS":"✗","BE":"~","SCRATCH":"─"}.get(t.get("outcome",""),"?")
                dircol = C.GREEN if t.get("direction")=="LONG" else C.RED
                print(f"  {clr(t['id'].ljust(9), C.WHITE)}"
                      f"{clr(t['date'].ljust(12), C.GRAY)}"
                      f"{clr(t.get('direction','—')[:5].ljust(7), dircol)}"
                      f"{clr(str(t.get('or_width','—'))+'pts'.ljust(8), C.YELLOW)}"
                      f"{clr(str(t.get('entry_price','—')).ljust(9), C.WHITE)}"
                      f"{clr(f'{sign}${abs(pnl):,.0f}'.ljust(11), C.GREEN if pnl>=0 else C.RED)}"
                      f"{clr(f'{lt}({sc})'.ljust(6), gcol)}"
                      f"{clr(str(emoji)+' '+str(t.get('outcome','—')), ocol)}")

            print(f"  {clr('─'*w, C.GRAY)}")

        print(clr("\n  [1] Log New Trade   [2] View Stats   [3] Export Monthly   [4] Export All   [0] Back\n", C.GRAY))
        choice = input(clr("  Select: ", C.WHITE)).strip()

        if choice == "0":
            break
        elif choice == "1":
            journal_log_trade()
        elif choice == "2":
            journal_stats()
        elif choice == "3":
            journal_export_month_prompt(data)
        elif choice == "4":
            journal_export_all(data)

def journal_stats():
    clear()
    print(box_title("PERFORMANCE STATISTICS", C.CYAN))
    data   = journal_load()
    trades = data["trades"]

    if not trades:
        print(clr("\n  No trades to analyse.\n", C.YELLOW))
        input(clr("  Press Enter...", C.GRAY))
        return

    wins   = [t for t in trades if t.get("outcome")=="WIN"]
    losses = [t for t in trades if t.get("outcome")=="LOSS"]
    bes    = [t for t in trades if t.get("outcome")=="BE"]
    wr     = len(wins)/len(trades)*100

    win_pnl  = [t.get("pnl_usd",0) for t in wins]
    loss_pnl = [t.get("pnl_usd",0) for t in losses]
    all_pnl  = [t.get("pnl_usd",0) for t in trades]

    avg_win  = sum(win_pnl)/len(win_pnl)   if win_pnl  else 0
    avg_loss = sum(loss_pnl)/len(loss_pnl) if loss_pnl else 0
    pf       = abs(avg_win/avg_loss)        if avg_loss else 0
    net      = sum(all_pnl)

    grades   = [grade_trade(t)[0] for t in trades]
    avg_grade= sum(grades)/len(grades)

    # Streak analysis
    streak, best_streak, worst_streak, cur_streak = 0, 0, 0, 0
    last_outcome = None
    for t in trades:
        o = t.get("outcome","")
        if o == last_outcome:
            cur_streak += 1
        else:
            cur_streak = 1
            last_outcome = o
        if o == "WIN":  best_streak  = max(best_streak, cur_streak)
        if o == "LOSS": worst_streak = max(worst_streak, cur_streak)

    print(section("OVERALL", C.GREEN))
    stats = [
        ("Total Trades",       f"{len(trades)}"),
        ("Win / Loss / BE",    f"{len(wins)}W  {len(losses)}L  {len(bes)}BE"),
        ("Win Rate",           f"{wr:.1f}%"),
        ("Net P&L",            f"{'+'if net>=0 else ''}${net:,.0f}"),
        ("Avg Win",            f"+${avg_win:,.0f}"),
        ("Avg Loss",           f"-${abs(avg_loss):,.0f}"),
        ("Profit Factor",      f"{pf:.2f}"),
        ("Best Win Streak",    f"{best_streak} trades"),
        ("Worst Loss Streak",  f"{worst_streak} trades"),
        ("Avg Trade Grade",    f"{avg_grade:.0f}/100"),
    ]
    for label, val in stats:
        col = C.GREEN if "+" in val or ("%" in val and float(val.replace("%","")) > 65) else C.WHITE
        print(f"  {clr(label.ljust(22), C.GRAY)} {clr(val, col, C.BOLD)}")

    # OR width win rate breakdown
    print(section("WIN RATE BY OR WIDTH", C.YELLOW))
    buckets = [("50–80", 50, 80), ("80–120", 80, 120), ("120–160", 120, 160), ("160–200", 160, 200)]
    for label, lo, hi in buckets:
        bt = [t for t in trades if lo <= t.get("or_width",0) < hi]
        if bt:
            bw = [t for t in bt if t.get("outcome")=="WIN"]
            bwr = len(bw)/len(bt)*100
            bar = "█" * int(bwr/5)
            col = C.GREEN if bwr >= 70 else C.YELLOW if bwr >= 55 else C.RED
            print(f"  {clr(f'{label}pts'.ljust(12), C.GRAY)} {clr(bar.ljust(20), col)} {clr(f'{bwr:.0f}% ({len(bt)} trades)', col)}")

    # Partial close stats
    print(section("PARTIAL CLOSE STATS", C.BLUE))
    p_taken = [t for t in trades if t.get("partial_taken")=="Y"]
    p_none  = [t for t in trades if t.get("partial_taken")!="Y"]
    if p_taken:
        wr_p = len([t for t in p_taken if t.get("outcome")=="WIN"])/len(p_taken)*100
        avg_p = sum(t.get("pnl_usd",0) for t in p_taken)/len(p_taken)
        print(f"  {clr('With partial:'.ljust(22), C.GRAY)} {clr(f'WR {wr_p:.0f}%  Avg ${avg_p:,.0f}  ({len(p_taken)} trades)', C.GREEN)}")
    if p_none:
        wr_n = len([t for t in p_none if t.get("outcome")=="WIN"])/len(p_none)*100
        avg_n = sum(t.get("pnl_usd",0) for t in p_none)/len(p_none)
        print(f"  {clr('No partial:'.ljust(22), C.GRAY)} {clr(f'WR {wr_n:.0f}%  Avg ${avg_n:,.0f}  ({len(p_none)} trades)', C.YELLOW)}")

    print(f"\n  {clr('Journal path:', C.GRAY)} {JOURNAL_DIR}")
    input(clr("\n  Press Enter to return...", C.GRAY))

def journal_export_month_prompt(data):
    clear()
    print(box_title("EXPORT MONTHLY SUMMARY", C.CYAN))
    months = sorted(set(t["date"][:7] for t in data["trades"]))
    if not months:
        print(clr("\n  No trades to export.\n", C.YELLOW))
        input(clr("  Press Enter...", C.GRAY))
        return
    print(clr("\n  Available months:\n", C.GRAY))
    for i, m in enumerate(months, 1):
        count = len([t for t in data["trades"] if t["date"].startswith(m)])
        print(f"  {clr(str(i), C.WHITE, C.BOLD)}  {m}  ({count} trades)")
    print()
    choice = input(clr("  Select month number (or 0 to cancel): ", C.WHITE)).strip()
    if choice == "0" or not choice.isdigit():
        return
    idx = int(choice) - 1
    if 0 <= idx < len(months):
        ym   = months[idx]
        path = export_monthly_summary(data, ym)
        print(clr(f"\n  ✓ Exported: {path}", C.GREEN))
    input(clr("\n  Press Enter...", C.GRAY))

def journal_export_all(data):
    clear()
    print(box_title("EXPORT ALL TRADES", C.CYAN))
    trades = data["trades"]
    if not trades:
        print(clr("\n  No trades to export.\n", C.YELLOW))
        input(clr("  Press Enter...", C.GRAY))
        return
    print(clr(f"\n  Exporting {len(trades)} trades...\n", C.GRAY))
    for t in trades:
        path = export_trade_md(t)
        print(clr(f"  ✓ {t['id']}  →  {path.name}", C.GREEN))
    months = sorted(set(t["date"][:7] for t in trades))
    for ym in months:
        path = export_monthly_summary(data, ym)
        print(clr(f"  ✓ {ym} summary  →  {path.name}", C.CYAN))
    print(clr(f"\n  All exports saved to: {EXPORTS_DIR}", C.GRAY))
    input(clr("\n  Press Enter...", C.GRAY))

def run_journal():
    journal_view()

# ─── MAIN MENU ─────────────────────────────────────────────────────────────────
MENU_ITEMS = [
    ("1", "Session Timeline",      show_sessions,         C.BLUE),
    ("2", "Confluence Framework",  show_confluence,       C.GREEN),
    ("3", "Execution Steps",       show_execution,        C.CYAN),
    ("4", "Index Rotation",        show_indices,          C.PURPLE),
    ("5", "Exit Strategy Compare", show_exit_comparison,  C.YELLOW),
    ("6", "Trade Calculator",      run_calculator,        C.GREEN),
    ("7", "Daily Checklist",       run_checklist,         C.GREEN),
    ("8", "Prop Sizing  $50K MNQ", run_prop_sizing,       C.CYAN),
    ("9", "Trade Journal",         run_journal,           C.GREEN),
    ("0", "Exit",                  None,                  C.RED),
]

def main():
    while True:
        clear()
        w = width()
        print(clr("═" * w, C.GREEN))
        print(clr("║" + " " * ((w-42)//2) + "  NAS100 / NQ — S2 ORB TRADING PLAN  " + " " * ((w-42)//2) + "║", C.GREEN, C.BOLD))
        print(clr("║" + " " * ((w-40)//2) + "  Enhanced · Asia + London + Indices  " + " " * ((w-40)//2) + "║", C.GRAY))
        print(clr("═" * w, C.GREEN))
        print(clr(f"\n  {sgt_str()}\n", C.GRAY))

        # Quick status bar
        now = now_sgt()
        h = now.hour
        if 8 <= h < 10:
            status = clr("  🌏 ASIA SESSION — Mark highs and lows", C.PURPLE)
        elif 15 <= h < 17:
            status = clr("  🇬🇧 LONDON KILLZONE — Set your bias", C.BLUE)
        elif 21 <= h < 21 + 0.25:  # 9:00–9:15
            status = clr("  ⚡ NY PRE-MARKET — Final index check", C.YELLOW)
        elif h == 21 and now.minute >= 30 and now.minute < 45:
            status = clr("  ⚡ ORB WINDOW OPEN — Define range NOW", C.GREEN, C.BOLD)
        elif h == 21 and now.minute >= 45 or h == 22:
            status = clr("  🎯 ENTRY ZONE — Watch for 5m candle close", C.GREEN)
        elif h == 23 or h == 0:
            status = clr("  ⚠  NY LUNCH — No new entries", C.RED)
        else:
            status = clr("  ○  Market closed or off-hours", C.GRAY)

        print(f"  Current: {status}\n")

        # Key stats
        print(f"  {clr('Win Rate', C.GRAY)}: {clr('74.56%', C.GREEN, C.BOLD)}    "
              f"{clr('Profit Factor', C.GRAY)}: {clr('2.51', C.BLUE, C.BOLD)}    "
              f"{clr('Max Trade/Day', C.GRAY)}: {clr('1', C.YELLOW, C.BOLD)}\n")

        print(clr("  ─" * (w//2), C.GRAY))
        for key, label, _, color in MENU_ITEMS:
            bullet_sym = clr("▸", color)
            print(f"  {bullet_sym} {clr(key, C.WHITE, C.BOLD)}  {clr(label, color)}")

        print(clr("\n  ─" * (w//2), C.GRAY))
        print(clr("\n  NOT FINANCIAL ADVICE · PERSONAL USE ONLY · SGT UTC+8\n", C.GRAY, C.DIM))

        choice = input(clr("  Select > ", C.WHITE)).strip()

        for key, _, fn, _ in MENU_ITEMS:
            if choice == key:
                if fn is None:
                    clear()
                    print(clr("\n  Goodbye. Trade safe. 📊\n", C.GREEN))
                    sys.exit(0)
                fn()
                break
        else:
            pass  # invalid input, just loop

if __name__ == "__main__":
    main()
