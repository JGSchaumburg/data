# SEPTA canceled trips

Counts the bus, trolley and Metro trips SEPTA itself marked canceled in its
real-time feed, by route, direction and day, from January 2026. Output:
[`datasets/septa-region/septa-canceled-trips/`](../../datasets/septa-region/septa-canceled-trips/).

## Source

SEPTA publishes cancellations in its public GTFS-realtime trip updates feed
(`https://www3.septa.org/gtfsrt/septa-pa-us/Trip/rtTripUpdates.pb`): a
canceled trip carries `schedule_relationship = CANCELED`. The feed only shows
the current moment, so this pipeline reads an archive of it.

[gtfsrt.io](https://gtfsrt.io) has polled the feed about every 20 seconds
since 2026-01-04 and publishes one Parquet file per UTC day in a public
bucket, free to download with no key
([inventory](https://storage.googleapis.com/parquet.gtfsrt.io/inventory.json)).
It is run by Jarvus, not TFP (code:
[gtfs-realtime-archiver](https://github.com/JarvusInnovations/gtfs-realtime-archiver)).
This pipeline only reads it; issue #49's collector would give TFP its own copy
going forward.

## How to run

Needs Python 3.11+ and `duckdb` (`pip install duckdb`). DuckDB reads only the
columns it needs straight from the bucket, so the archive itself is never
downloaded. For 2026 the working files are about 110 MB, plus about 3.5 GB
for the unpacked schedules.

```bash
export TFP_DATA_DIR=/path/to/working/folder

python ../septa_gtfs_archive/fetch.py 2025-12-20 2026-12-16   # schedules in force
python fetch.py 2026-01-04 2026-12-16                         # 30-90 s per day
python aggregate.py                                           # writes the CSVs
```

`fetch.py` skips days it already has, so a daily run only fetches the new day.
For a full backfill, run several copies over different date ranges at once;
each writes its own files. Late-2026 files are bigger: give each copy about
2 GB (`TFP_MEMORY_LIMIT=2GB`, default 3GB).

## Method

1. **Fetch.** For each archive day, keep one status per trip per poll, then
   collapse each trip_id's polls into segments: an unbroken stretch with the
   same status. A status change or a gap over 10 minutes starts a new segment.
   Poll times come from the archive's file names, since early-2026 files
   have no fetch time column.
2. **Schedule.** For each day, take the GTFS version in force (the latest
   that took effect on or before it) and list every trip its calendars run
   that day, with its scheduled start.
3. **Match.** Each scheduled trip gets a window from 22 hours before its
   start to 2 hours after. The feed's segments for that trip_id inside the
   window belong to that day's trip. Until mid-November 2026 the feed carried
   no `start_date`, and SEPTA keeps many trip_ids listed for days at a time,
   so the day can't be read from the feed. The window works because SEPTA
   lists a trip about 45 minutes before it starts, posts most cancellations
   a few hours ahead (90% within about 7 hours), and drops the trip about an
   hour after it was due.
4. **Count.** A trip is canceled if the feed had it marked canceled at its
   scheduled start (the last status seen by then). A trip marked canceled and
   put back before its start is a reversed cancellation, counted on its own. A scheduled trip the feed never listed
   is "not in feed", not "missed".

## Checks

`aggregate.py` prints two checks:

- On days where the feed carries `start_date` (mid-November 2026 on), the
  same canceled-or-not call made from SEPTA's own dates agrees with the
  window method on 825,938 of 826,073 trips.
- Of 157,638 trip_ids the feed listed, 5 matched no scheduled trip.

## Known limits

- Cancellations are SEPTA's own flags. A bus that never showed up but was not
  flagged is not counted here.
- No L or B: SEPTA's feed lists only a few of their trips, as schedule
  placeholders, so they are dropped (`UNTRACKED_ROUTES` in `aggregate.py`).
  Regional Rail has its own feed with train numbers for trip IDs; not covered
  yet.
- Before August 2026 the archiver sometimes skipped polls (fixed in its
  v0.10.1), so some days have fewer snapshots. The method uses the status at
  each trip's start, so a thinner day still works unless a gap covers it.
- Holidays are counted as the weekday they fall on.
- Collection gaps in the archive are listed per day in `coverage_by_day.csv`.
