# Derived data check

Rebuilds derived datasets from the committed files and fails if any output differs from what is committed. A change to an input (election results, legislators, stations, a build script) then can't merge while the files built from it are stale. Before this check existed, the district summary kept House 143 and 147 as "uncounted" for days after those results were updated.

- **Run:** `bash pipelines/checks/check_derived.sh` (quick) or `bash pipelines/checks/check_derived.sh --full [CACHE_DIR]`, on a clean working tree. `PYTHON` picks the interpreter.
- **Quick** (seconds, needs `duckdb`, see `requirements.txt`): the Accelerate cost sources and district summary, which read only committed files, and the bus delay validation (`septa_vehicle_tracking/validate.py`).
- **Full** (about 2 minutes, also needs `../septa_gtfs_update/requirements.txt`): first the Regional Rail station districts, then every GTFS build through [`../septa_gtfs_update/rebuild.sh`](../septa_gtfs_update/rebuild.sh). These download TIGER/Line, GTFS and Census blocks to `CACHE_DIR`. It's needed for inputs that also feed the station files, such as a seat's 2026 result.
- **If it fails:** run the same command on your branch and commit the files it changes. If a file you didn't touch changed, an outside source (a district map, the City's Council layer) may have changed. Say so in the pull request.
- **In GitHub Actions:** [`.github/workflows/derived-data-check.yml`](../../.github/workflows/derived-data-check.yml) runs the quick check on every pull request that touches `datasets/`, `pipelines/` or the capital tracker's data. It also runs the full check when the pull request touches an input of the map or GTFS builds. It is read-only and changes nothing.
- **Not covered:** builds whose sources can't be rebuilt from the repo alone (the DVRPC PDFs and TIP layer, palegis bill pages, the private Key Advantage file, the raw vehicle positions).
