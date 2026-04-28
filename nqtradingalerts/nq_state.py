#!/usr/bin/env python3
"""
nq_state.py
Reads ~/.nq_state.json written by the daemon.
Import this in nq_trading_plan.py to auto-populate fields.
"""

import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

STATE_FILE = Path.home() / ".nq_state.json"
SGT        = timezone(timedelta(hours=8))


def load() -> dict:
    """Load current daemon state. Returns empty dict if unavailable."""
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def is_fresh(state: dict, max_age_mins: int = 5) -> bool:
    """Check if state was updated within max_age_mins."""
    updated = state.get("last_updated")
    if not updated:
        return False
    try:
        ts = datetime.strptime(updated, "%Y-%m-%d %H:%M SGT").replace(tzinfo=SGT)
        age = (datetime.now(SGT) - ts).total_seconds() / 60
        return age <= max_age_mins
    except Exception:
        return False


def status_line(state: dict) -> str:
    """One-line status for display in CLI menus."""
    if not state:
        return "  [Daemon: offline — run nq_daemon.py on server]"

    zone    = state.get("current_killzone", "UNKNOWN")
    price   = state.get("last_price")
    updated = state.get("last_updated", "?")
    fresh   = is_fresh(state)

    price_str = f"NQ {price:,.1f}" if price else "NQ N/A"
    stale_str = "" if fresh else "  [STALE]"
    return f"  [Daemon: {zone} | {price_str} | {updated}{stale_str}]"


def get_or_levels(state: dict) -> dict:
    """
    Returns OR levels if locked and valid, else None values.
    Use to pre-populate calculator.
    """
    if not state:
        return {"or_high": None, "or_low": None, "or_width": None, "or_valid": False}
    return {
        "or_high":  state.get("or_high"),
        "or_low":   state.get("or_low"),
        "or_width": state.get("or_width"),
        "or_valid": state.get("or_valid", False),
        "or_locked": state.get("or_locked", False),
    }


def get_session_levels(state: dict) -> dict:
    """Returns Asia and London H/L for checklist pre-population."""
    return {
        "asia_high":    state.get("asia_high"),
        "asia_low":     state.get("asia_low"),
        "asia_locked":  state.get("asia_locked", False),
        "london_high":  state.get("london_high"),
        "london_low":   state.get("london_low"),
        "london_locked": state.get("london_locked", False),
    }


def get_index_snapshot(state: dict) -> dict:
    """Returns latest index % changes."""
    return {
        "nq_pct":  state.get("nq_pct"),
        "es_pct":  state.get("es_pct"),
        "ym_pct":  state.get("ym_pct"),
        "rty_pct": state.get("rty_pct"),
    }


def print_summary(state: dict):
    """Print a formatted state summary for CLI display."""
    if not state:
        print("  Daemon offline. State file not found.")
        print(f"  Expected: {STATE_FILE}")
        return

    fresh = is_fresh(state)
    stale = "" if fresh else " [STALE — daemon may be offline]"

    print(f"  Updated:      {state.get('last_updated', 'N/A')}{stale}")
    print(f"  Killzone:     {state.get('current_killzone', 'N/A')}")
    print(f"  NQ Price:     {state.get('last_price', 'N/A')}")

    nq  = state.get("nq_pct")
    es  = state.get("es_pct")
    ym  = state.get("ym_pct")
    rty = state.get("rty_pct")

    def fmt_pct(label, val):
        if val is None:
            return f"  {label}: N/A"
        sign = "+" if val >= 0 else ""
        return f"  {label}: {sign}{val:.2f}%"

    print(fmt_pct("  NQ %", nq))
    print(fmt_pct("  ES %", es))
    print(fmt_pct("  YM %", ym))
    print(fmt_pct("  RTY%", rty))

    asia_h = state.get("asia_high")
    asia_l = state.get("asia_low")
    if asia_h and asia_l:
        locked = " [locked]" if state.get("asia_locked") else " [live]"
        print(f"  Asia H/L:     {asia_h:.1f} / {asia_l:.1f}{locked}")
    else:
        print("  Asia H/L:     not yet tracked")

    lon_h = state.get("london_high")
    lon_l = state.get("london_low")
    if lon_h and lon_l:
        locked = " [locked]" if state.get("london_locked") else " [live]"
        print(f"  London H/L:   {lon_h:.1f} / {lon_l:.1f}{locked}")
    else:
        print("  London H/L:   not yet tracked")

    or_h = state.get("or_high")
    or_l = state.get("or_low")
    or_w = state.get("or_width")
    if or_h and or_l:
        locked  = " [locked]" if state.get("or_locked") else " [tracking]"
        valid   = " VALID" if state.get("or_valid") else " INVALID"
        print(f"  OR High/Low:  {or_h:.1f} / {or_l:.1f} ({or_w:.1f}pts){valid}{locked}")
    else:
        print("  OR:           not yet tracked")


if __name__ == "__main__":
    state = load()
    print_summary(state)
