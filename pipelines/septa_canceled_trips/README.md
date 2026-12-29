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
python by_district.py                                         # district tables, from the CSVs
```

`fetch.py` skips days it already has, so a daily run only fetches the new day.
For a full backfill, run several copies over different date ranges at once;
each writes its own files. Late-2026 files are bigger: give each copy about
2 GB (`TFP_MEMORY_LIMIT=2GB`, default 3GB).

## Method

1. **Fetch.** For each archive day, keep one status per trip per poll, then
   collapse each trip_id's polls into segments: an unbroken stretch with the
   same status and `start_date`. A change in either, or a gap over 10
   minutes, starts a new segment. Poll times come from the archive's file
   names, since early-2026 files have no fetch time column.
2. **Schedule.** For each day, take the GTFS version in force (the latest
   that took effect on or before it) and list every trip its calendars run
   that day, with its scheduled start.
3. **Match.** Segments cut at a file's edge are joined back into runs. A run
   belongs to the day its `start_date` names; the feed carries one from
   2026-10-08. Before that, each scheduled trip gets a window from 22 hours
   before its start to 2 hours after, and a run belongs to the trip whose
   window it *began* in. Going by where a run began matters: until October,
   SEPTA listed a running trip only once it had started, but left a canceled
   trip listed for hours after it was due, often into the next day's window.
4. **Count.** A trip is canceled if the feed had it marked canceled 5 minutes
   after its scheduled start, still listed it that way within 30 minutes of
   the start, and did not list it running later. A trip marked
   canceled and then put back, before or after its start, is a reversed
   cancellation, counted on its own. A scheduled trip the feed never listed is
   "not in feed", not "missed".

## Checks

`aggregate.py` prints these checks:

- From 2026-10-08, where the feed gives the day, the window rule alone picks
  the same day for 34,667 of 34,667 canceled runs.
- 3,070 trips were marked canceled at their start but listed running 5 to 113
  minutes later (median 23). They count as reversed, not canceled.
- 3,020 more had their cancellation drop out of the feed over 30 minutes
  before the start and never come back. They also count as reversed.
- Of 157,638 trip_ids the feed listed, 5 matched no scheduled trip.

Where the method switches on 2026-10-08 the rate doesn't jump: 2.9% of trips
canceled in the two weeks before, 3.0% in the two weeks after.
`validate.py` checks the tables against each other.

## By district

`by_district.py` reads only committed files: `route_day.csv`, the districts
each bus route runs through (`septa-bus-routes.csv`) and the districts where
each trolley route has a stop. It writes `district_month.csv` and
`district_summary.csv`. A route's trips count in full in every district it
serves. The GTFS update reruns it (`../septa_gtfs_update/rebuild.sh`), since a
new schedule can change which districts a route touches.

## Known limits

- Cancellations are SEPTA's own flags. A bus that never showed up but was not
  flagged is not counted here.
- No L or B trains: SEPTA's feed lists only a few of their trips, as schedule
  placeholders, so L1, B1, B2 and B3 are dropped (`UNTRACKED_ROUTES` in
  `aggregate.py`). The L1 OWL and B1 OWL buses stay in.
  Regional Rail has its own feed with train numbers for trip IDs; not covered
  yet.
- Before August 2026 the archiver sometimes skipped polls (fixed in its
  v0.10.1), so some days have fewer snapshots. The method uses the status at
  each trip's start, so a thinner day still works unless a gap covers it.
- `fetch.py` won't fetch a UTC day that hasn't ended, so a day is never saved
  half-finished.
- Holidays get SEPTA's holiday schedule; only the `day_type` label calls them
  by their weekday.
- Collection gaps in the archive are listed per day in `coverage_by_day.csv`;
  `full_coverage` is `false` on days with a gap over 30 minutes.
- On 2026-02-22 SEPTA issued two schedule versions; the feed used the earlier
  one's trip IDs, the pipeline the later one's, so about 70 canceled runs that
  day match no trip. It was a storm day.
