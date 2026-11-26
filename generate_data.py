"""Make a realistic but fully synthetic set of exports so the pipeline can be run by anyone.

    python generate_data.py --out sample_data --seed 7
"""
import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from kpipipe import config

ACCOUNTS = ["Gulf Refining Company Ltd.", "Gulf Petrochemicals Co", "North Harbor Industries",
            "Desert Solar LLC", "Red Sea Logistics Group", "Al Noor Construction", "Sandbox Test Account"]
AGENTS = list(config.EXT_TO_AGENT.values())
EXT = {v: k for k, v in config.EXT_TO_AGENT.items()}


def hms(seconds):
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def main(out, seed):
    rnd = random.Random(seed)
    out = Path(out)
    out.mkdir(exist_ok=True)
    start = datetime(2026, 1, 1)
    # Fake numbers from one obviously made-up block, so no real person can be in the data.
    customers = [f"0500001{n:03d}" for n in rnd.sample(range(1000), 160)]
    tests = ["0500000001", "0500000002"]

    # Tickets
    tickets = []
    for i in range(1, 241):
        opened = start + timedelta(days=rnd.uniform(0, 320), hours=rnd.uniform(7, 20))
        state = rnd.choices(["Closed", "Resolved", "Open", "Work in Progress", "Cancelled"],
                            [55, 20, 12, 10, 3])[0]
        resolved = opened + timedelta(days=rnd.expovariate(1 / 6)) if state in {"Closed", "Resolved"} else None
        prefix = "CS" if opened < datetime(2026, 7, 30) else rnd.choice(["CMPL", "CMPL", "INV"])
        tickets.append({
            "Number": f"{prefix}{i:07d}", "Account": rnd.choice(ACCOUNTS + [""] * (i % 97 == 0)),
            "State": state, "Priority": rnd.choice(["1 - Critical", "2 - High", "3 - Moderate", "4 - Low"]),
            "Opened": opened, "Resolved": resolved,
            "Subcategory": "" if prefix == "INV" else rnd.choice(["Device Issue", "Network Connectivity Issue", "Question"]),
        })
    tdf = pd.DataFrame(tickets)
    tdf = pd.concat([tdf, tdf.sample(5, random_state=seed)])  # re-exported duplicates
    tdf.to_csv(out / "tickets_export.csv", index=False)

    # SLA rows, with some on-hold resets
    sla = []
    for t in tickets:
        for _ in range(rnd.choice([1, 1, 1, 2])):
            pct = round(rnd.uniform(5, 115), 1)
            stage = ("Completed" if t["State"] == "Closed" else
                     "Paused" if t["State"] == "Resolved" else rnd.choice(["In progress", "Paused"]))
            stop = t["Resolved"] if stage != "In progress" else None
            sla.append({"Task": t["Number"], "SLA definition": "Resolution", "Stage": stage,
                        "Business elapsed percentage": pct, "Start time": t["Opened"], "Stop time": stop})
    pd.DataFrame(sla).to_csv(out / "task_sla_export.csv", index=False)

    # Inbound calls
    calls = []
    for _ in range(2600):
        d = start + timedelta(days=rnd.uniform(0, 320), seconds=rnd.uniform(0, 86400))
        caller = rnd.choice(customers + tests * 3)
        ev = rnd.choices(["COMPLETECALLER", "COMPLETEAGENT", "ABANDON"], [45, 40, 15])[0]
        wait = int(rnd.expovariate(1 / 25))
        calls.append({"Date": d, "Queue": rnd.choice(["Arabic", "English"]),
                      "Agent": "" if ev == "ABANDON" else rnd.choice(AGENTS),
                      "Caller number": caller, "Event": ev, "Wait time": hms(wait),
                      "Talk time": hms(0 if ev == "ABANDON" else int(rnd.expovariate(1 / 180)))})
    cdf = pd.DataFrame(calls)
    cdf.to_csv(out / "inbound_calls.csv", index=False)

    # Post-call CSAT, mostly from answered calls, plus noise the gates must catch
    answered = cdf[cdf["Event"] != "ABANDON"].sample(700, random_state=seed)
    csat = []
    for _, c in answered.iterrows():
        agent = c["Agent"] if rnd.random() > 0.05 else rnd.choice(AGENTS)
        csat.append({"Date": c["Date"] + timedelta(minutes=2), "Phone number": c["Caller number"],
                     "Agent extension": EXT[agent] if rnd.random() > 0.02 else "7999",
                     "Score": rnd.choices([1, 2, "--"], [80, 15, 5])[0]})
    for _ in range(40):
        csat.append({"Date": start, "Phone number": rnd.choice(customers), "Agent extension": "7001", "Score": 1})
    pd.DataFrame(csat).to_csv(out / "call_csat.csv", index=False)

    # Outbound
    outb = []
    for _ in range(1400):
        d = start + timedelta(days=rnd.uniform(0, 320), hours=rnd.uniform(8, 17))
        ev = rnd.choices(["COMPLETEAGENT", "COMPLETECALLER", "CANCEL", "BUSY", "CHANUNAVAIL"], [35, 15, 35, 8, 7])[0]
        outb.append({"Date": d, "Agent": rnd.choice(AGENTS + ["Consultant One"]),
                     "Phone number": "+966" + rnd.choice(customers)[1:], "Event": ev,
                     "Wait time": hms(rnd.randint(3, 30)),
                     "Talk time": hms(int(rnd.expovariate(1 / 120)) if ev.startswith("COMPLETE") else 0)})
    pd.DataFrame(outb).to_csv(out / "outbound_calls.csv", index=False)
    print(f"Synthetic exports written to {out}/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="sample_data")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    main(a.out, a.seed)
