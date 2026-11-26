"""Small pure functions. Each one is covered by tests/test_rules.py."""
import re
import pandas as pd

from . import config


def parse_hms(value):
    """'HH:MM:SS', 'MM:SS' or 'SS' to whole seconds. None when blank or unreadable."""
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == "":
        return None
    try:
        parts = [int(p) for p in str(value).strip().split(":")]
    except ValueError:
        return None
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 1:
        return parts[0]
    return None


def phone_key(value):
    """Digits only, no leading zero, no 966 country code, no trailing '.0' from Excel.
    '0501234567', '501234567', 501234567.0 and '+966501234567' all give the same key."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = "".join(ch for ch in s if ch.isdigit()).lstrip("0")
    if s.startswith("966") and len(s) >= 12:
        s = s[3:].lstrip("0")
    return s


def short_account(name):
    """Map a long legal account name to a short display name."""
    if name is None or (isinstance(name, float) and pd.isna(name)) or str(name).strip() == "":
        return "Unassigned"
    low = str(name).strip().lower()
    for keyword, short in config.ACCOUNT_SHORT_NAMES:
        if keyword in low:
            return short
    # Unknown account: strip legal endings so it still reads short.
    return re.sub(r"[\s,.-]*\b(company|co|ltd|limited|llc|inc|group)\b\.?\s*$", "",
                  str(name).strip(), flags=re.I) or str(name).strip()


def ticket_prefix(number):
    m = re.match(r"^([A-Za-z]+)", str(number).strip())
    return m.group(1).upper() if m else ""


def sla_basis(stage, ticket_state, elapsed_pct):
    """Decide whether an SLA row is final, and why.

    Completed                      -> final
    Paused and ticket resolved     -> final (clock froze at resolution)
    Still running but >= 100%      -> final breach (a breach cannot be undone)
    anything else                  -> open
    """
    stage = str(stage).strip()
    state = str(ticket_state).strip()
    if stage == "Completed":
        return "Completed"
    if stage == "Paused" and state in {"Resolved", "Closed", "Cancelled"}:
        return "Resolved, SLA paused"
    if elapsed_pct is not None and not pd.isna(elapsed_pct) and float(elapsed_pct) >= 100:
        return "Breached while open"
    return "Open"


def csat_gate(score, phone, extension, answered_by_number):
    """Four checks before a survey answer counts as a real response.

    Returns (matched_agent, is_real, reason)."""
    try:
        score = int(float(score))
    except (TypeError, ValueError):
        return "", 0, "no valid score (1/2)"
    if score not in (1, 2):
        return "", 0, "no valid score (1/2)"
    key = phone_key(phone)
    if key in config.TEST_NUMBERS:
        return "", 0, "test number"
    agents = answered_by_number.get(key, set())
    if not agents:
        return "", 0, "no matching answered call"
    agent = config.EXT_TO_AGENT.get(str(extension).strip())
    if agent is None:
        return "", 0, f"extension {extension} not mapped"
    if agent not in agents:
        return agent, 0, f"{agent} did not answer a call from this number"
    return agent, 1, ""


def detect_kind(columns):
    """Classify an export by its headers. Returns a table name or None."""
    cols = {str(c).strip().lower() for c in columns}
    if {"number", "opened"} <= cols:
        return "tickets"
    if {"task", "sla definition", "stage"} <= cols:
        return "sla"
    if {"phone number", "agent extension", "score"} <= cols:
        return "csat"
    if {"date", "agent", "phone number", "event", "wait time"} <= cols and "queue" not in cols:
        return "outbound"
    if {"date", "queue", "agent", "caller number", "event", "wait time"} <= cols:
        return "inbound"
    return None
