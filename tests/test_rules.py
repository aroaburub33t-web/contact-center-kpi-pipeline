import pandas as pd
import pytest

from kpipipe import config
from kpipipe.build import build_inbound, build_sla, build_tickets
from kpipipe.rules import csat_gate, detect_kind, parse_hms, phone_key, short_account, sla_basis


@pytest.mark.parametrize("raw", ["0501234567", "501234567", 501234567.0, "+966501234567", "966 50 123 4567"])
def test_phone_key_variants_match(raw):
    assert phone_key(raw) == "501234567"


def test_parse_hms():
    assert parse_hms("01:02:03") == 3723
    assert parse_hms("02:05") == 125
    assert parse_hms("") is None
    assert parse_hms("abc") is None


def test_specific_account_keyword_wins_over_shorter_one():
    assert short_account("Gulf Refining Company Ltd.") == "GulfRef"
    assert short_account("Gulf Petrochemicals Co") == "Gulf Petro"
    assert short_account("Brand New Trading Co") == "Brand New Trading"
    assert short_account("") == "Unassigned"


@pytest.mark.parametrize("stage,state,pct,expected", [
    ("Completed", "Closed", 50, "Completed"),
    ("Paused", "Resolved", 80, "Resolved, SLA paused"),
    ("Paused", "Awaiting Info", 80, "Open"),
    ("In progress", "Open", 120, "Breached while open"),
    ("In progress", "Open", 40, "Open"),
])
def test_sla_basis(stage, state, pct, expected):
    assert sla_basis(stage, state, pct) == expected


def test_csat_gates():
    answered = {"501234567": {"Lina Haddad"}}
    assert csat_gate(1, "0501234567", "7001", answered) == ("Lina Haddad", 1, "")
    assert csat_gate("--", "0501234567", "7001", answered)[1] == 0
    assert csat_gate(1, "0500000001", "7001", answered)[2] == "test number"
    assert csat_gate(1, "0599999999", "7001", answered)[2] == "no matching answered call"
    assert csat_gate(1, "0501234567", "7999", answered)[2].startswith("extension")
    assert csat_gate(1, "0501234567", "7002", answered)[1] == 0


def test_detect_kind():
    assert detect_kind(["Number", "Opened", "State"]) == "tickets"
    assert detect_kind(["Date", "Queue", "Agent", "Caller number", "Event", "Wait time"]) == "inbound"
    assert detect_kind(["Date", "Agent", "Phone number", "Event", "Wait time"]) == "outbound"
    assert detect_kind(["foo"]) is None


def test_inbound_drops_test_numbers_and_short_abandons_only():
    raw = pd.DataFrame([
        {"Date": "2026-01-01 10:00", "Queue": "A", "Agent": "Lina Haddad", "Caller number": "0501111111",
         "Event": "COMPLETEAGENT", "Wait time": "00:00:03", "Talk time": "00:00:02"},
        {"Date": "2026-01-01 10:05", "Queue": "A", "Agent": "", "Caller number": "0502222222",
         "Event": "ABANDON", "Wait time": "00:00:05", "Talk time": "00:00:00"},
        {"Date": "2026-01-01 10:06", "Queue": "A", "Agent": "", "Caller number": "0503333333",
         "Event": "ABANDON", "Wait time": "00:00:45", "Talk time": "00:00:00"},
        {"Date": "2026-01-01 10:07", "Queue": "A", "Agent": "Omar Faris", "Caller number": "0500000001",
         "Event": "COMPLETEAGENT", "Wait time": "00:00:10", "Talk time": "00:01:00"},
    ])
    kept, excluded = build_inbound(raw)
    assert len(kept) == 2                      # a 2 second answered call still counts
    assert set(excluded["exclude_reason"]) == {"test number", f"abandoned under {config.SHORT_ABANDON_SECONDS}s"}


def test_sla_keeps_latest_row_after_hold_and_resume():
    tickets = pd.DataFrame([{"Number": "CS1", "Account": "Al Noor Co", "State": "Closed", "Priority": "3",
                             "Opened": "2026-01-01", "Resolved": "2026-01-05", "Subcategory": "Question"}])
    t, _ = build_tickets(tickets)
    sla = pd.DataFrame([
        {"Task": "CS1", "SLA definition": "Resolution", "Stage": "Completed",
         "Business elapsed percentage": 120, "Stop time": "2026-01-02"},
        {"Task": "CS1", "SLA definition": "Resolution", "Stage": "Completed",
         "Business elapsed percentage": 60, "Stop time": "2026-01-05"},
    ])
    out = build_sla(sla, t)
    assert len(out) == 1 and out.iloc[0]["sla_met"] == 1
