"""Scan a folder of exports, build every table, write SQLite plus audit CSVs.

    python -m kpipipe.run --inputs sample_data --db kpi.db
    python -m kpipipe.run --inputs sample_data --dry-run
"""
import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from .build import build_csat, build_inbound, build_outbound, build_sla, build_tickets
from .rules import detect_kind


def read_any(path):
    return pd.read_csv(path) if path.suffix.lower() == ".csv" else pd.read_excel(path)


def load_folder(folder):
    found = {}
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() not in {".csv", ".xlsx"}:
            continue
        df = read_any(path)
        kind = detect_kind(df.columns)
        print(f"  [{kind or 'unknown':8s}] {path.name}")
        if kind:
            found.setdefault(kind, []).append(df)
    return {k: pd.concat(v, ignore_index=True) for k, v in found.items()}


def summary(tables):
    t, s, inb, out, cs = (tables.get(k) for k in ("tickets", "sla", "inbound", "outbound", "csat"))
    lines = []
    if t is not None:
        lines.append(f"tickets   {len(t):>6}")
    if s is not None:
        closed = s[s["is_open"] == 0]
        rate = closed["sla_met"].mean() * 100 if len(closed) else 0
        lines.append(f"sla       {len(s):>6}  compliance {rate:.1f}% of {len(closed)} closed")
    if inb is not None:
        lines.append(f"inbound   {len(inb):>6}  answered {inb['is_answered'].mean() * 100:.1f}%")
    if out is not None:
        lines.append(f"outbound  {len(out):>6}  connect rate {out['is_answered'].mean() * 100:.1f}%")
    if cs is not None:
        real = cs[cs["is_real_response"] == 1]
        sat = (real["satisfaction"] == "Satisfied").mean() * 100 if len(real) else 0
        lines.append(f"csat      {len(cs):>6}  real {len(real)}, satisfied {sat:.1f}%")
    return "\n".join(lines)


def run(inputs, db, dry_run=False):
    print(f"Scanning {Path(inputs).resolve()}")
    raw = load_folder(inputs)
    tables, audit = {}, {}

    if "tickets" in raw:
        tables["tickets"], audit["tickets_excluded"] = build_tickets(raw["tickets"])
        if "sla" in raw:
            tables["sla"] = build_sla(raw["sla"], tables["tickets"],
                                      audit["tickets_excluded"]["Number"].astype(str))
    if "inbound" in raw:
        tables["inbound"], audit["inbound_excluded"] = build_inbound(raw["inbound"])
        if "csat" in raw:
            tables["csat"] = build_csat(raw["csat"], tables["inbound"])
    if "outbound" in raw:
        tables["outbound"], audit["outbound_excluded"] = build_outbound(raw["outbound"])

    print("\n" + summary(tables))
    if dry_run:
        print("\nDry run, nothing written.")
        return tables

    with sqlite3.connect(db) as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False)
    for name, df in audit.items():
        df.to_csv(Path(db).with_name(f"{name}.csv"), index=False)
    print(f"\nWrote {len(tables)} tables to {db} and {len(audit)} audit files next to it.")
    return tables


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", default="sample_data")
    ap.add_argument("--db", default="kpi.db")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not Path(args.inputs).exists():
        sys.exit(f"Input folder not found: {args.inputs}")
    run(args.inputs, args.db, args.dry_run)


if __name__ == "__main__":
    main()
