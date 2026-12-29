#!/usr/bin/env bash
# Rerun every build that reads SEPTA GTFS, in the order their READMEs give.
# Usage: bash rebuild.sh [CACHE_DIR]   (run with the Python that has requirements.txt installed)
# Downloads (GTFS, TIGER/Line, Council districts, Census 2020 blocks) go to CACHE_DIR and are not committed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cache="${1:-$(mktemp -d)}"
py="${PYTHON:-python}"
acc="$repo/pipelines/septa_accelerate_stations"
out="$repo/datasets/septa-region/septa-accelerate-station-service"

cd "$acc"
"$py" build.py "$out" "$cache"
"$py" build_plan_projects.py "$out" "$cache"
"$py" ../septa_bus_routes/build.py "$repo/datasets/septa-region/septa-bus-routes" "$cache"
"$py" build_district_summary.py "$out/septa-accelerate-district-summary.csv"
"$py" build_frequent_coverage.py "$out" "$cache"
# again, to pick up the two share columns from the coverage file
"$py" build_district_summary.py "$out/septa-accelerate-district-summary.csv"
# Canceled trips by district reads the bus routes' districts and the trolley stops by district.
"$py" ../septa_canceled_trips/by_district.py
