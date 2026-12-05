"""Place SEPTA unfunded projects that name a station in Pennsylvania House, Senate and Council districts.

Only projects whose name is a station are placed, and only by looking the station up in
the Accelerate station file. Everything else (programs, fleets, corridors with no stated extent)
is left unplaced rather than guessed. Pairs are hand-reviewed, listed below.
Usage: python build.py OUT.csv
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UNFUNDED = ROOT / "datasets/septa-region/septa-fy27-unfunded-projects/septa-fy27-unfunded-projects.csv"
STATIONS = ROOT / "datasets/septa-region/septa-accelerate-station-service/septa-accelerate-stations.csv"

# unfunded project name -> (station file mode, station name)
PLACES = {
    "Fern Rock Transportation Center Pedestrian Access": ("Metro", "Fern Rock Transit Center"),
    "Logan Station": ("Metro", "Logan"),
    "Lombard-South Station": ("Metro", "Lombard-South"),
    "Ellsworth-Federal Station": ("Metro", "Ellsworth-Federal"),
    "Lawndale Station Grade Separation & High-Level Platforms": ("Regional Rail", "Lawndale"),
    "NRG Station Ventilation Improvements, Phase 2": ("Metro", "NRG Station"),
}

# The Accelerate station file leaves Council district blank for Lawndale: its station point
# sits 10-20 m outside the 2024 Council District 9 polygon (rail right of way), and the
# city's boundary layer returns District 9 as the only district within 20 m. Checked
# 2026-12-05 against the Council Districts 2024 layer. Applied here only, not to the
# station file.
COUNCIL_NEAREST = {("Regional Rail", "Lawndale"): "9"}


def main(out):
    stations = {(r["mode"], r["station"]): r for r in csv.DictReader(open(STATIONS))}
    rows = []
    for u in csv.DictReader(open(UNFUNDED)):
        s = stations[PLACES[u["project"]]] if u["project"] in PLACES else None
        rows.append({
            "county": u["county"], "status": u["status"], "project": u["project"],
            "value_millions": u["value_millions"],
            "placement": "station" if s else "not placed",
            "station": s["station"] if s else "", "station_mode": s["mode"] if s else "",
            "council_district": (s["council_district"] or COUNCIL_NEAREST.get((s["mode"], s["station"]), "")) if s else "",
            "house_district": s["house_district"] if s else "",
            "senate_district": s["senate_district"] if s else "",
        })
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    placed = [r for r in rows if r["placement"] == "station"]
    print(f"{len(rows)} projects, {len(placed)} placed, ${sum(float(r['value_millions']) for r in placed):.2f}M placed")


if __name__ == "__main__":
    main(sys.argv[1])
