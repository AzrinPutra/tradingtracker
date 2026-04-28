#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════╗
║        NQ FUTURES — PROP RISK CALCULATOR v1.0           ║
║        Fixed 1% | $50K Account | $2K Max Loss           ║
╚══════════════════════════════════════════════════════════╝
"""

import sys
import os

# ── Constants ──────────────────────────────────────────────
ACCOUNT_SIZE    = 50_000
MAX_LOSS_LIMIT  = 2_000
MINI_PV         = 20      # $ per point — Mini NQ (NQ)
MICRO_PV        = 2       # $ per point — Micro NQ (MNQ)
RISK_PCT        = 0.01    # 1%

# ── ANSI Colors ────────────────────────────────────────────
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    CYAN   = "\033[96m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    RED    = "\033[91m"
    DIM    = "\033[2m"
    WHITE  = "\033[97m"
    BLUE   = "\033[94m"

def clr(text, *codes):
    return "".join(codes) + str(text) + C.RESET

def divider(char="─", width=58, color=C.DIM):
    return clr(char * width, color)

def header():
    os.system("clear 2>/dev/null || cls 2>/dev/null || true")
    print()
    print(clr("╔══════════════════════════════════════════════════════════╗", C.CYAN))
    print(clr("║", C.CYAN) + clr("        NQ FUTURES — PROP RISK CALCULATOR v1.0          ", C.BOLD, C.WHITE) + clr("║", C.CYAN))
    print(clr("║", C.CYAN) + clr("        Fixed 1% · $50K Account · $2K Max Loss           ", C.DIM) + clr("║", C.CYAN))
    print(clr("╚══════════════════════════════════════════════════════════╝", C.CYAN))
    print()

# ── Core Calculation ───────────────────────────────────────
def calculate(sl_points, lot_type, equity=None):
    base        = equity if equity else ACCOUNT_SIZE
    risk_dollar = base * RISK_PCT
    pv          = MINI_PV if lot_type == "mini" else MICRO_PV
    contracts_f = risk_dollar / (sl_points * pv)
    contracts   = int(contracts_f)          # floor
    actual_loss = contracts * sl_points * pv
    dollar_pp   = contracts * pv
    margin_est  = contracts * (1700 if lot_type == "mini" else 170)
    target_2r   = contracts * sl_points * 2 * pv
    target_3r   = contracts * sl_points * 3 * pv
    risk_pct_actual = (actual_loss / base * 100) if contracts > 0 else 0
    buffer      = MAX_LOSS_LIMIT - actual_loss

    return {
        "risk_dollar":      risk_dollar,
        "contracts_exact":  contracts_f,
        "contracts":        contracts,
        "actual_loss":      actual_loss,
        "dollar_pp":        dollar_pp,
        "margin_est":       margin_est,
        "target_2r":        target_2r,
        "target_3r":        target_3r,
        "risk_pct_actual":  risk_pct_actual,
        "buffer":           buffer,
        "over_limit":       actual_loss > MAX_LOSS_LIMIT,
        "pv":               pv,
        "base":             base,
    }

# ── Meter Bar ──────────────────────────────────────────────
def meter(value, maximum, width=30):
    pct  = min(value / maximum, 1.0)
    fill = int(pct * width)
    bar  = "█" * fill + "░" * (width - fill)
    if pct > 0.90:
        color = C.RED
    elif pct > 0.70:
        color = C.YELLOW
    else:
        color = C.CYAN
    return clr(bar, color), pct * 100

# ── Display Results ────────────────────────────────────────
def display_result(r, sl_points, lot_type, mode_label):
    label = "MICRO (MNQ)" if lot_type == "micro" else "MINI (NQ)"
    over  = r["over_limit"]

    print(divider("─"))
    print(clr(f"  RISK MODE : ", C.DIM) + clr(mode_label, C.CYAN, C.BOLD))
    print(clr(f"  CONTRACT  : ", C.DIM) + clr(label, C.WHITE, C.BOLD) +
          clr(f"  ·  ${r['pv']}/pt", C.DIM))
    print(clr(f"  SL        : ", C.DIM) + clr(f"{sl_points} pts", C.WHITE) +
          clr(f"  ·  {sl_points * 4} ticks", C.DIM))
    print(divider("─"))

    # Contract size — big
    contract_color = C.RED if over else C.CYAN
    print()
    print(clr(f"  CONTRACTS TO TRADE", C.DIM))
    print(clr(f"  ► {r['contracts']}", C.BOLD, contract_color) +
          clr(f"   ({r['contracts_exact']:.2f} exact)", C.DIM))
    print()
    print(divider("─"))

    # Core metrics
    rows = [
        ("Risk Base",           f"${r['base']:,.0f}"),
        ("1% Risk $",           clr(f"${r['risk_dollar']:,.2f}", C.CYAN)),
        ("Actual Max Loss",     clr(f"${r['actual_loss']:,.2f}", C.RED if over else C.GREEN)),
        ("Actual Risk %",       clr(f"{r['risk_pct_actual']:.3f}%", C.YELLOW if r['risk_pct_actual'] > 1.2 else C.GREEN)),
        ("$ per Point",         f"${r['dollar_pp']:,.2f}"),
        ("Est. Margin",         f"${r['margin_est']:,}"),
        ("2R Target (+{} pts)".format(sl_points * 2),  clr(f"+${r['target_2r']:,.0f}", C.GREEN)),
        ("3R Target (+{} pts)".format(sl_points * 3),  clr(f"+${r['target_3r']:,.0f}", C.GREEN)),
    ]
    for key, val in rows:
        print(f"  {clr(key + ':', C.DIM):<28} {val}")

    # Prop limit meter
    print()
    bar, pct = meter(r["actual_loss"], MAX_LOSS_LIMIT)
    print(clr(f"  PROP LIMIT  [{bar}]  {pct:.1f}%", C.DIM if not over else C.RED))
    if over:
        print(clr(f"  ⚠  EXCEEDS LIMIT BY ${abs(r['buffer']):,.2f} — REDUCE SIZE", C.RED, C.BOLD))
    else:
        print(clr(f"  Buffer remaining: ${r['buffer']:,.2f}", C.DIM))
    print()

# ── Quick Compare Table ────────────────────────────────────
def quick_compare(lot_type, equity=None):
    print(divider("─"))
    print(clr("  QUICK COMPARE — 150 / 175 / 200 pt stops", C.DIM))
    print(divider("─"))
    header_row = f"  {'SL':>6}  {'Ticks':>6}  {'Contracts':>10}  {'Max Loss':>10}  {'Buffer':>10}"
    print(clr(header_row, C.DIM))
    print(divider("·", 58))
    for sl in [150, 175, 200]:
        r = calculate(sl, lot_type, equity)
        flag = clr(" ✓", C.GREEN) if not r["over_limit"] else clr(" ✗", C.RED)
        print(f"  {sl:>5}pt  {sl*4:>5}tk  "
              f"{r['contracts']:>9}  "
              f"${r['actual_loss']:>9,.0f}  "
              f"${r['buffer']:>9,.0f}{flag}")
    print()

# ── Framework Rules ────────────────────────────────────────
def show_framework():
    rules = [
        ("01", "Never risk more than 1% per trade",
         "Fixed $500 on $50K. Predictable, prop-safe, always 4 losses to the $2K wall."),
        ("02", "Hard stop at $2,000 total cumulative loss",
         "Track running P&L. If down $1,500, next trade max risk is $500. Then stop for the day."),
        ("03", "Always use 150–200 point stop losses",
         "Sub-150pt stops get swept on NQ. Place beyond key structure or ATR-based levels."),
        ("04", "Minimum 2:1 R:R before entry",
         "175pt SL = 350pt target minimum. No exceptions. No trade without a clear target."),
        ("05", "Use Micros (MNQ) for precise sizing",
         "At 175pt SL: 5 MNQ = $1,750 risk — under limit. Micros give you granularity Minis can't."),
        ("06", "Scale into winners only",
         "Add contracts only after 1R in profit. Never average down. NQ moves too fast."),
        ("07", "Trade high-probability sessions only",
         "London open (3–5am ET) · NYSE open (9:30–11am ET). Avoid midday chop."),
        ("08", "Consecutive loss protocol",
         "2 losses in a row → cut size 50% for next 2 trades. Then return to full size."),
        ("09", "Why Fixed 1% beats Compounding on prop accounts",
         "Compounding drifts out of sync with your $2K ceiling. Fixed = always 4 clean losses to limit."),
        ("10", "Never revenge trade after hitting >$1,500 loss",
         "At $1,500 down you have $500 left. One standard trade. Take it clean or walk away."),
    ]
    print()
    print(clr("╔══════════════════════════════════════════════════════════╗", C.BLUE))
    print(clr("║         NQ PROP TRADING FRAMEWORK — CORE RULES          ║", C.BOLD, C.WHITE))
    print(clr("╚══════════════════════════════════════════════════════════╝", C.BLUE))
    print()
    for num, title, desc in rules:
        print(clr(f"  [{num}] ", C.CYAN, C.BOLD) + clr(title, C.WHITE, C.BOLD))
        print(clr(f"       {desc}", C.DIM))
        print()

# ── Input Helpers ──────────────────────────────────────────
def prompt(text, default=None, cast=str, valid=None):
    hint = f" [{default}]" if default is not None else ""
    while True:
        try:
            raw = input(clr(f"  {text}{hint}: ", C.CYAN)).strip().strip("\r\n")
            if raw == "" and default is not None:
                return cast(default)
            val = cast(raw)
            if valid and val not in valid:
                print(clr(f"  → Choose from: {valid}", C.YELLOW))
                continue
            return val
        except (ValueError, KeyboardInterrupt):
            print(clr("  → Invalid input, try again.", C.YELLOW))

def pick_lot_type():
    print()
    print(clr("  Contract type:", C.DIM))
    print(clr("    1", C.CYAN) + "  Micro MNQ  ($2/pt)  ← recommended for sizing precision")
    print(clr("    2", C.CYAN) + "  Mini  NQ   ($20/pt)")
    choice = prompt("Select", default="1", cast=str, valid=["1", "2"])
    return "micro" if choice == "1" else "mini"

# ── Main Menu ──────────────────────────────────────────────
def main():
    while True:
        header()
        print(clr("  MENU", C.DIM))
        print(clr("  1", C.CYAN) + "  Position Size Calculator")
        print(clr("  2", C.CYAN) + "  Framework & Rules")
        print(clr("  3", C.CYAN) + "  Quick Compare (150/175/200pt stops)")
        print(clr("  q", C.CYAN) + "  Quit")
        print()
        choice = prompt("Select", default="1", cast=str, valid=["1","2","3","q"])

        if choice == "q":
            print(clr("\n  Good trading. Protect the account first.\n", C.DIM))
            sys.exit(0)

        elif choice == "2":
            show_framework()
            input(clr("  Press Enter to return to menu...", C.DIM))

        elif choice in ("1", "3"):
            header()
            lot_type = pick_lot_type()

            print()
            print(clr("  Stop Loss in Points (150–200 recommended):", C.DIM))
            sl_points = prompt("SL points", default=175, cast=int)

            print()
            print(clr("  Risk mode:", C.DIM))
            print(clr("    1", C.CYAN) + "  Fixed 1% on $50,000  ← recommended for prop accounts")
            print(clr("    2", C.CYAN) + "  Compound 1% on current equity")
            mode = prompt("Select", default="1", cast=str, valid=["1","2"])

            equity = None
            mode_label = "Fixed 1% · $50,000 base"
            if mode == "2":
                equity = prompt("Current equity ($)", default=50000, cast=float)
                mode_label = f"Compound 1% · ${equity:,.0f} equity"

            header()
            r = calculate(sl_points, lot_type, equity)

            if choice == "1":
                display_result(r, sl_points, lot_type, mode_label)
            quick_compare(lot_type, equity)

            input(clr("  Press Enter to return to menu...", C.DIM))

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(clr("\n\n  Exited. Good trading.\n", C.DIM))
        sys.exit(0)
