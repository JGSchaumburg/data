"""Attach the Aug 2026 bus network redesign's before/after trips to each SEPTA bus route.

Reads the redesign analysis's route_changes.csv (matched Wednesday, Saturday and Sunday,
Fall 2025 vs Fall 2026) and the SEPTA bus routes dataset, joined on route number.
Usage: python build.py OUT.csv
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHANGES = ROOT / "analyses/septa-bus-network-redesign/results/schedule/route_changes.csv"
ROUTES = ROOT / "datasets/septa-region/septa-bus-routes/septa-bus-routes.csv"
DAYS = ["wednesday", "saturday", "sunday"]


def main(out):
    changes = {}
    for r in csv.DictReader(open(CHANGES)):
        changes.setdefault(r["route_key"], {})[r["day"]] = r
    routes = {r["route"]: r for r in csv.DictReader(open(ROUTES))}
    rows = []
    for key in sorted(set(changes) | set(routes), key=lambda k: (not k.isdigit(), int(k) if k.isdigit() else 0, k)):
        c, b = changes.get(key, {}), routes.get(key, {})
        row = {
            "route": key,
            "name_2026": b.get("name", ""),
            "in_2026_bus_routes_file": "true" if b else "false",
            "in_redesign_comparison": "true" if c else "false",
            "service_kind": b.get("service_kind", ""),
            "septa_frequent_weekday": b.get("septa_frequent_weekday", ""),
            "council_districts": b.get("council_districts", ""),
        }
        for d in DAYS:
            x = c.get(d, {})
            row[f"{d[:3]}_status"] = x.get("status", "")
            row[f"{d[:3]}_trips_before"] = x.get("trips_before", "")
            row[f"{d[:3]}_trips_after"] = x.get("trips_after", "")
            row[f"{d[:3]}_trips_delta"] = x.get("trips_delta", "")
        rows.append(row)
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    both = sum(1 for r in rows if r["in_2026_bus_routes_file"] == r["in_redesign_comparison"] == "true")
    print(f"{len(rows)} routes, {both} in both sources")


if __name__ == "__main__":
    main(sys.argv[1])
