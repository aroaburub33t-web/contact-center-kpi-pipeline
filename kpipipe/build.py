"""Table builders. Each takes raw export rows and returns (table, excluded_rows).

Nothing is silently dropped: every removed row goes to an audit table with a reason.
"""
import hashlib

import pandas as pd

from . import config
from .rules import csat_gate, parse_hms, phone_key, sla_basis, short_account, ticket_prefix


def _hash(*parts):
    return hashlib.sha1("|".join(map(str, parts)).encode("utf-8")).hexdigest()[:16]


def build_tickets(raw):
    df = raw.copy()
    df["Account"] = df["Account"].astype("string")
    is_test = df["Account"].str.lower().str.contains("|".join(config.TEST_ACCOUNT_KEYWORDS), na=False)
    no_account = df["Account"].isna() | (df["Account"].str.strip() == "")
    excluded = df[is_test | no_account].assign(
        exclude_reason=is_test.map({True: "test account", False: "no account"})[is_test | no_account])
    df = df[~(is_test | no_account)].drop_duplicates(subset=["Number"], keep="last").copy()

    df["Account"] = df["Account"].map(short_account)
    df["Opened"] = pd.to_datetime(df["Opened"], errors="coerce")
    df["Resolved"] = pd.to_datetime(df["Resolved"], errors="coerce")
    df["opened_date"] = df["Opened"].dt.date

    minutes = (df["Resolved"] - df["Opened"]).dt.total_seconds() / 60
    # Whole numbers and no blanks: BI tools often type a nullable integer column as text.
    df["Has Resolution Time"] = minutes.notna().astype(int)
    df["Resolution Minutes"] = minutes.round().fillna(-1).astype(int)

    df["Status Group"] = df["State"].map(
        lambda s: "Closed" if s in {"Closed", "Cancelled"} else "Resolved" if s == "Resolved" else "Open")
    df["Category"] = [
        "Billing" if ticket_prefix(n) == "INV" else (sub if isinstance(sub, str) and sub.strip() else "Uncategorized")
        for n, sub in zip(df["Number"], df["Subcategory"])
    ]
    new_prefixes = sorted({ticket_prefix(n) for n in df["Number"]} - config.KNOWN_TICKET_PREFIXES)
    if new_prefixes:
        print(f"  ! new ticket prefix(es): {new_prefixes}. Add them to KNOWN_TICKET_PREFIXES.")
    return df, excluded


def build_sla(raw, tickets, excluded_numbers=()):
    df = raw.copy()
    df = df[~df["Task"].astype(str).isin(set(excluded_numbers))]
    usable = df["Task"].notna() & df["Business elapsed percentage"].notna()
    if (~usable).any():
        print(f"  ! sla: {int((~usable).sum())} unusable row(s) dropped (blank task or elapsed %)")
    df = df[usable].copy()

    # A ticket put on hold and resumed gets a new SLA row each time. The latest stop wins.
    df["Stop time"] = pd.to_datetime(df["Stop time"], errors="coerce")
    df = df.sort_values("Stop time", na_position="first").drop_duplicates(["Task", "SLA definition"], keep="last")

    lookup = tickets[["Number", "Account", "State"]].rename(columns={"Number": "Task"})
    df = df.merge(lookup, on="Task", how="left")
    df["Account"] = df["Account"].fillna("Unassigned")
    df["State"] = df["State"].fillna("Unknown")

    df["sla_met"] = (df["Business elapsed percentage"] < 100).astype(int)
    df["sla_basis"] = [sla_basis(s, st, p) for s, st, p in
                       zip(df["Stage"], df["State"], df["Business elapsed percentage"])]
    df["is_open"] = (df["sla_basis"] == "Open").astype(int)
    return df


def build_inbound(raw):
    df = raw.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Event"] = df["Event"].astype(str).str.strip().str.upper()
    df["wait_seconds"] = df["Wait time"].map(parse_hms)
    df["talk_seconds"] = df["Talk time"].map(parse_hms)

    is_test = df["Caller number"].map(phone_key).isin(config.TEST_NUMBERS)
    is_short = (df["Event"] == "ABANDON") & (df["wait_seconds"] < config.SHORT_ABANDON_SECONDS) & ~is_test
    excluded = pd.concat([
        df[is_test].assign(exclude_reason="test number"),
        df[is_short].assign(exclude_reason=f"abandoned under {config.SHORT_ABANDON_SECONDS}s"),
    ])
    df = df[~(is_test | is_short)].copy()

    df["is_answered"] = df["Event"].isin(config.ANSWERED_EVENTS).astype(int)
    df["call_date"] = df["Date"].dt.date
    df["call_hour"] = df["Date"].dt.hour
    df["call_id"] = [_hash(d, phone_key(p), a, e, w) for d, p, a, e, w in
                     zip(df["Date"], df["Caller number"], df["Agent"], df["Event"], df["Wait time"])]
    df = df.drop_duplicates("call_id")
    return df, excluded


def build_outbound(raw):
    df = raw.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Event"] = df["Event"].astype(str).str.strip().str.upper()
    df["Agent"] = df["Agent"].astype(str).str.strip()

    def status(row):
        if phone_key(row["Phone number"]) in config.TEST_NUMBERS:
            return "test number"
        if row["Agent"].lower() in config.NON_TEAM_AGENTS:
            return "not a team agent"
        if row["Event"] in config.OUTBOUND_NO_RING_EVENTS:
            return "line unavailable"
        return ""

    df["exclude_reason"] = df.apply(status, axis=1)
    excluded = df[df["exclude_reason"] != ""]
    df = df[df["exclude_reason"] == ""].drop(columns="exclude_reason").copy()
    df["outcome"] = df["Event"].map(config.OUTBOUND_OUTCOME).fillna("Other")
    df["is_answered"] = df["Event"].isin(config.ANSWERED_EVENTS).astype(int)
    df["wait_seconds"] = df["Wait time"].map(parse_hms).fillna(0).astype(int)
    df["talk_seconds"] = df["Talk time"].map(parse_hms).fillna(0).astype(int)
    df["call_date"] = df["Date"].dt.date
    return df, excluded


def build_csat(raw, inbound):
    """Flags, never deletes. Report on rows where is_real_response = 1."""
    answered = inbound[inbound["is_answered"] == 1]
    by_number = {}
    for key, grp in answered.groupby(answered["Caller number"].map(phone_key)):
        by_number[key] = set(grp["Agent"].astype(str).str.strip())

    df = raw.copy()
    results = [csat_gate(s, p, e, by_number) for s, p, e in
               zip(df["Score"], df["Phone number"], df["Agent extension"])]
    df["matched_agent"] = [r[0] for r in results]
    df["is_real_response"] = [r[1] for r in results]
    df["exclude_reason"] = [r[2] for r in results]
    df["satisfaction"] = pd.to_numeric(df["Score"], errors="coerce").map({1: "Satisfied", 2: "Not satisfied"})
    unmapped = sorted({r[2] for r in results if r[2].startswith("extension")})
    if unmapped:
        print(f"  ! csat: {unmapped}. Real answers from these agents are not counted until mapped.")
    return df
