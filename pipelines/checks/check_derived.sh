#!/usr/bin/env bash
# Rebuild derived files from what is committed and fail if any of them differs, so a change to an
# input (election results, legislators, stations, a build script) can't leave its outputs stale.
#
# Usage: bash pipelines/checks/check_derived.sh [--full] [CACHE_DIR]
#   default  builds that read only committed files: the Accelerate cost sources and district summary,
#            canceled trips by district, and the bus delay and canceled trips validations. About 5
#            seconds; needs duckdb.
#   --full   also the builds that download maps and GTFS (Regional Rail station districts, then every
#            GTFS build through ../septa_gtfs_update/rebuild.sh). About 2 minutes; needs the packages in
#            ../septa_gtfs_update/requirements.txt. Downloads go to CACHE_DIR, not the repo.
# Run it on a clean working tree: it compares against what git has. PYTHON picks the interpreter.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
py="${PYTHON:-python}"
full=false
if [[ "${1:-}" == "--full" ]]; then full=true; shift; fi
cache="${1:-$(mktemp -d)}"
cd "$repo"
if [[ -n "$(git status --porcelain -- datasets)" ]]; then
  echo "datasets/ has uncommitted changes; commit or stash them first so the comparison means something." >&2
  exit 2
fi

if $full; then
  "$py" pipelines/regional_rail_station_districts/build.py \
    datasets/septa-region/regional-rail-station-districts/regional-rail-station-districts.csv "$cache"
  bash pipelines/septa_gtfs_update/rebuild.sh "$cache"
fi
(cd pipelines/septa_accelerate_stations && "$py" build_cost_sources.py && "$py" build_district_summary.py)
(cd pipelines/septa_vehicle_tracking && "$py" validate.py)
(cd pipelines/septa_canceled_trips && "$py" by_district.py && "$py" validate.py)

if git diff --quiet -- datasets; then
  echo "Derived files match what is committed."
  exit 0
fi
echo
echo "These derived files differ from what is committed:"
git diff --stat -- datasets
echo
git diff -- datasets | head -60
cat <<MSG

To fix: run   bash pipelines/checks/check_derived.sh$($full && echo " --full")   on a clean checkout of this
branch and commit the files it changes. If the difference is in a file you didn't touch, an outside
source (a district map, the City's Council layer) may have changed; say so in the pull request.
MSG
exit 1
