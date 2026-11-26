# Contact center KPI pipeline

This takes five exports from a ticketing system and a phone system and loads them into one SQLite database that Power BI (or any BI tool) can read.

I built the original at work for a customer success and call center team. This is a new version written from scratch. The data is fake and made by `generate_data.py`, so there is no company data or code in this repo.

![Report](docs/report.png)

## The exports

| Export | Table |
|---|---|
| Ticket export | `tickets` |
| Ticket SLA export | `sla` |
| Inbound call log | `inbound` |
| Outbound call log | `outbound` |
| Post-call survey | `csat` |

You drop the files in one folder. The pipeline works out which export is which from the column names, so the file names do not matter.

## Rules it applies

- Calls from test and internal numbers are removed. Phone numbers are cleaned first, so `0501234567`, `501234567.0` and `+966501234567` count as the same number.
- If a caller hangs up after less than 20 seconds of waiting, the call is removed. Answered calls always count, even short ones.
- When a ticket goes on hold and comes back, the SLA export adds a new row. Only the latest row is kept.
- An SLA is treated as final when it is completed, when it is paused on a resolved ticket, or when it has already gone past 100%.
- A survey answer only counts if the score is valid, the number is not a test number, there was an answered call from that number, and the agent extension matches the agent who took the call. Answers that fail are kept in the table with the reason, not deleted.
- Long account names are shortened using a keyword list. The list is checked in order, so a longer keyword has to come before a shorter one inside it. There is a test for this.

Every removed row is written to an audit CSV with the reason. All the rules are in `kpipipe/config.py`.

## Run it

```
pip install -r requirements.txt
python generate_data.py
python -m kpipipe.run --inputs sample_data
python -m kpipipe.report
pytest
```

`kpipipe.run` writes `kpi.db` and the audit CSVs. `kpipipe.report` writes `report.html`.

Output from the fake data:

```
tickets      211
sla          211  compliance 82.2% of 169 closed
inbound     2287  answered 92.2%
outbound    1114  connect rate 53.5%
csat         740  real 664, satisfied 84.0%
```

## Notes

- Number columns never have blanks. pandas reads a SQLite whole-number column with a blank in it as decimals, and Power BI can then load it as text. Resolution time uses `-1` for "not resolved" plus a separate flag column.
- If a new ticket prefix or an unknown agent extension shows up, the pipeline prints a warning. That usually means something changed in the source system.
- Each run replaces the tables, so running the same files twice gives the same result.

## Files

| File | What it has |
|---|---|
| `kpipipe/config.py` | The rules |
| `kpipipe/rules.py` | Small functions, all tested |
| `kpipipe/build.py` | One function per table |
| `kpipipe/run.py` | Reads the folder, writes the database |
| `kpipipe/report.py` | The HTML report |
| `generate_data.py` | Makes the fake exports |
