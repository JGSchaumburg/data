# SEPTA GTFS releases

**One-line summary:** Every schedule (GTFS) release SEPTA has published on GitHub, one row per release, with the size and SHA-256 that GitHub records for its zip, so anyone can confirm which file a number in this repo was built from.

## Source

- **Original source:** SEPTA, [septadev/GTFS releases](https://github.com/septadev/GTFS/releases), read through the GitHub REST API. The feeds themselves are not stored here.
- **Pulled on:** refreshed daily by [`.github/workflows/septa-gtfs-update.yml`](../../../.github/workflows/septa-gtfs-update.yml). A change reaches this file only through a reviewed pull request, so the commit history gives the date of each change. First pulled 2026-12-05.
- **Geography:** SEPTA bus, trolley, Metro and Regional Rail schedules
- **Time period covered:** schedules starting 2015-07-20 to the newest release (376 releases as first pulled)

## Processing

One row per published release; drafts are left out. Values are GitHub's, unchanged, except that `schedule_start` and `reissue` are read from the tag and the `sha256:` prefix is dropped from the digest. Rows are sorted by schedule start, then publication time. There is no column for when the list was fetched, so rerunning the script gives the same file unless SEPTA adds, removes or re-uploads a release. Script: [`pipelines/septa_gtfs_update/manifest.py`](../../../pipelines/septa_gtfs_update/manifest.py).

## Files

| File | Format | Description |
|---|---|---|
| `septa-gtfs-releases.csv` | CSV | One row per release |

## Columns

| Column | Type | Units | Description |
|---|---|---|---|
| `tag` | text | | Release tag as SEPTA wrote it, e.g. `v202611220`. Use it to download: `https://github.com/septadev/GTFS/releases/download/<tag>/<asset>` |
| `schedule_start` | date | | Date the schedule takes effect, from the tag |
| `reissue` | text | | What follows the date in the tag: `0`, `1`, ... in current tags (a later number reissues the same schedule), `1`, `2` after a dot in some 2015–2017 tags, blank when the tag is the date alone |
| `published_at` | timestamp (UTC) | | When SEPTA published the release |
| `asset` | text | | Name of the zip holding the feeds (`gtfs_public.zip`, spelled differently twice). Blank if the release has none |
| `asset_bytes` | integer | bytes | Size of that zip |
| `asset_sha256` | text | | SHA-256 of that zip as GitHub records it. Blank where GitHub recorded none |
| `asset_uploaded_at` | timestamp (UTC) | | When the zip was last uploaded. Well after `published_at`, or changed from an earlier version of this file, means SEPTA replaced the zip under the same tag |
| `other_assets` | text | | Other files attached to the release, separated by `; ` |

## Known gaps and caveats

- **SEPTA replaces zips under the same tag.** As first pulled, 53 zips were uploaded more than 10 minutes after their release was published, some days or weeks later (`v202507010`: 13 days). Nothing records what the earlier files were. A tag alone does not pin a schedule; the tag plus `asset_sha256` (or size and upload time) does. From now on this file catches each replacement.
- **Checksums only from June 2025.** GitHub recorded a SHA-256 for 41 zips, `v202506151` onward. Older rows have size and upload time but no checksum. To check an older file, download it and compare its size.
- **Three releases have no feed zip.** `v20170528` and `v202011140` carry only `google_rail.zip`, and `v202104181` has no files.
- **Feeds are not mirrored.** If SEPTA deletes a release, this file keeps its row only until the next refresh, and the pull request flags the row as removed. The zip itself is gone unless someone kept a copy.
- **Which release a dataset uses** is stated in that dataset's README, e.g. [SEPTA bus routes](../septa-bus-routes/).

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
