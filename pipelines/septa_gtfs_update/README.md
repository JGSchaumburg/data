# SEPTA GTFS update

Moves the datasets built from SEPTA's schedule (GTFS) to a newer release. A scheduled workflow, [`.github/workflows/septa-gtfs-update.yml`](../../.github/workflows/septa-gtfs-update.yml), runs it every day and opens a pull request when SEPTA publishes a new release. A person reviews and merges it. Nothing is pushed to `main`.

- **Source:** [septadev/GTFS releases](https://github.com/septadev/GTFS/releases). The tag is the start date plus a reissue digit: `v202611220` is the first issue of the schedule starting 2026-11-22.
- **Changes:** `GTFS_TAG` in [`septa_accelerate_stations/build.py`](../septa_accelerate_stations/build.py), which every GTFS build reads; the measured days (`DAYS`) in [`septa_bus_routes/build.py`](../septa_bus_routes/build.py); and the release, start date and measured days quoted in those scripts and their READMEs. Then [`rebuild.sh`](rebuild.sh) reruns every build that reads GTFS and writes the new files into `datasets/septa-region/septa-bus-routes/` and `datasets/septa-region/septa-accelerate-station-service/`.
- **Run by hand:**
  ```bash
  pip install -r pipelines/septa_gtfs_update/requirements.txt
  python pipelines/septa_gtfs_update/update.py latest                # newest release
  python pipelines/septa_gtfs_update/update.py apply v202611220 CACHE_DIR
  bash pipelines/septa_gtfs_update/rebuild.sh CACHE_DIR              # about a minute
  ```
  `update.py` needs only the standard library. The builds need the pinned packages in `requirements.txt`. Downloads (the 27 MB GTFS zip, TIGER/Line, Council districts, the 57 MB Census 2020 block file) go to `CACHE_DIR` and are not committed.
- **Measured days:** a Wednesday, Saturday and Sunday in the first Monday-to-Sunday week, on or after the start date, in which neither the bus nor the rail feed removes service on any day (no `calendar_dates.txt` row with `exception_type` 2). That skips holiday weeks. For `v202611010` it gives 2026-11-18, 11-21 and 11-22, the days that were picked by hand.
- **Release list:** `python manifest.py [OUTPUT_CSV]` writes [`datasets/septa-region/septa-gtfs-releases/`](../../datasets/septa-region/septa-gtfs-releases/): every release with the size and SHA-256 GitHub records for its zip. Standard library only; downloads nothing but the list. `python manifest.py diff OLD NEW` describes what changed. SEPTA sometimes replaces a zip under the same tag, so this list is how a later reader can tell which file a number came from.
- **Checks:** `update.py apply` stops if any text it expects to replace is missing, so a reworded README is caught instead of left on the old release. The builds keep their own checks.

## The workflow

- **When:** daily at 11:23 UTC (a few API calls when nothing changed; while an update pull request is waiting, the daily run stops early); by hand from the Actions tab (optionally for a given tag, or as a dry run that only builds); and as a dry run on pull requests that change these scripts or the workflow.
- **What it does:** the `build` job, with a read-only token, refreshes the release list and finds the newest release. If that release is newer than `GTFS_TAG`, it runs `update.py apply` and `rebuild.sh`. If only the release list changed (a new release it can't use yet, a replaced zip, a deleted release), it changes only the list. It stops if nothing changed, or if the update branch already proposes exactly this, and otherwise saves the diff as the `gtfs-update` artifact. On `main` only, the `pull-request` job, which runs no project code, commits that diff to the `automation/septa-gtfs-update` branch and opens or updates one pull request. The description lists what a reviewer should check, and flags replaced or removed releases.
- **Permissions:** `contents: read` for the workflow. The `pull-request` job alone gets `contents: write` (to push its branch) and `pull-requests: write` (to open the pull request), with the built-in `GITHUB_TOKEN`. No other secrets.
- **Your fixes are kept:** if the open update pull request has commits from people, a newer release does not replace it; the workflow comments on the pull request instead. Merge or close it and the next run proposes the newest release.
- **Repository setting:** GitHub must allow Actions to open pull requests (Settings → Actions → General → Workflow permissions → "Allow GitHub Actions to create and approve pull requests"). Pull requests opened with `GITHUB_TOKEN` do not start other workflows.
- **A closed, unmerged update** is not proposed again until SEPTA publishes a newer release. To retry the same one, delete the `automation/septa-gtfs-update` branch or run the workflow by hand.
