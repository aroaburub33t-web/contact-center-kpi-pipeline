"""Business rules in one place. Change these, rerun, and every table follows."""

# Internal and test lines. Calls from these are removed and their CSAT is flagged.
TEST_NUMBERS = {"500000001", "500000002", "138000000"}

# An abandoned call counts only if the caller waited at least this long.
SHORT_ABANDON_SECONDS = 20

ANSWERED_EVENTS = {"COMPLETECALLER", "COMPLETEAGENT"}

# Outbound: events that mean the call never rang, and people who are not agents.
OUTBOUND_NO_RING_EVENTS = {"CHANUNAVAIL"}
NON_TEAM_AGENTS = {"consultant one"}
OUTBOUND_OUTCOME = {"COMPLETEAGENT": "Answered", "COMPLETECALLER": "Answered",
                    "CANCEL": "No answer", "BUSY": "Busy"}

# The CSAT export records the agent by extension, the call log by name.
EXT_TO_AGENT = {
    "7001": "Lina Haddad", "7002": "Omar Faris", "7003": "Sara Nasser",
    "7004": "Yousef Karim", "7005": "Huda Salem",
}

# Ordered (keyword, display name). First match wins, so a specific keyword must sit
# above any shorter keyword it contains ("gulf refining" above "gulf").
ACCOUNT_SHORT_NAMES = [
    ("gulf refining", "GulfRef"),
    ("gulf", "Gulf Petro"),
    ("north harbor", "North Harbor"),
    ("desert solar", "Desert Solar"),
    ("red sea logistics", "RSL"),
    ("al noor", "Al Noor"),
]
TEST_ACCOUNT_KEYWORDS = ("sandbox",)

KNOWN_TICKET_PREFIXES = {"CS", "CMPL", "INV"}
