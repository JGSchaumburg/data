# SEPTA canceled trips

**One-line summary:** Bus, trolley and Metro trips SEPTA marked canceled in its
own real-time feed, by route, direction and day, January to December 2026.

## Source

- **Original source:** SEPTA's GTFS-realtime trip updates feed
  (`https://www3.septa.org/gtfsrt/septa-pa-us/Trip/rtTripUpdates.pb`), as
  archived by [gtfsrt.io](https://gtfsrt.io) (code:
  [gtfs-realtime-archiver](https://github.com/JarvusInnovations/gtfs-realtime-archiver));
  schedules from [septadev/GTFS](https://github.com/septadev/GTFS/releases)
- **Pulled on:** 2026-12-17
- **Geography:** SEPTA bus, trolley and Metro (M1). Not the L or B (see caveats)
- **Time period covered:** 2026-01-05 to 2026-12-15, 345 service days

## Processing

Built by [`pipelines/septa_canceled_trips/`](../../../pipelines/septa_canceled_trips/),
which describes the method in full. In short:

1. Every trip on the published schedule each day is checked against the feed.
2. A trip counts as **canceled** if the feed had it marked canceled at its
   scheduled start. A trip marked canceled and put back before then is a
   **reversed cancellation**, counted separately.
3. Until mid-November 2026 the feed gave no date with each trip, so the day
   comes from the schedule. Where the feed does give the date, the two agree
   on 825,938 of 826,073 trips.

Over the year: 4,311,657 trips scheduled, 173,420 canceled (4.0%), 8,645
cancellations reversed. Leaving out the storm days below, 3.5%.

## Files

| File | Rows | Description |
| --- | --- | --- |
| `route_day.csv` | 97,502 | Route × direction × day |
| `route_month.csv` | 1,936 | Route × month |
| `coverage_by_day.csv` | 345 | Network totals and archive coverage each day |

## Columns

`route` and `direction_id` are text (routes include `47M`, `T1`, `L1 OWL`).
In DuckDB use `read_csv(..., types = {'route': 'VARCHAR'})`, in pandas
`dtype={"route": str}`.

| Column | Type | Units | Description |
| --- | --- | --- | --- |
| `service_date` | date | | Service day; after-midnight trips count toward the day before |
| `month` | text | YYYY-MM | Month of the service day |
| `day_type` | text | | `weekday`, `saturday` or `sunday`; holidays count as their weekday |
| `mode` | text | | `bus`, `trolley`, `trackless_trolley` or `metro`, from GTFS `route_type` |
| `route` | text | | Route as published in GTFS (`route_short_name`), upper-cased |
| `direction_id` | text | | GTFS direction, `0` or `1` |
| `days` | integer | days | Days the route had scheduled trips that month |
| `trips_scheduled` | integer | trips | Trips on the published schedule |
| `trips_in_feed` | integer | trips | Scheduled trips the feed listed at least once |
| `trips_canceled` | integer | trips | Trips marked canceled at their scheduled start |
| `pct_canceled` | number | percent | `trips_canceled` ÷ `trips_scheduled` × 100 |
| `cancellations_reversed` | integer | trips | Trips marked canceled, then put back before their start |
| `polls` | integer | | Archive snapshots of the feed during the day (4 a.m. to 4 a.m.) |
| `minutes_collected` | integer | minutes | Minutes of that window with at least one snapshot, out of 1,440 (1,380 or 1,500 when clocks change overnight) |
| `longest_gap_minutes` | number | minutes | Longest stretch with no snapshot |

## Known gaps and caveats

- **Canceled means SEPTA flagged it.** A bus that never showed up without being
  flagged is not counted. A scheduled trip the feed never listed (about 4% a
  day) is in `trips_scheduled` but not `trips_in_feed`; it may have run
  untracked, so don't read it as missed.
- **Storm days.** SEPTA suspended all bus service for winter storms on
  2026-01-25 to 01-27 and 2026-02-22 to 02-23, and the feed marked those trips
  canceled (6,187 on 1/26; 8,821 on 2/23). Leave them out or call them out when
  comparing routes or months.
- **No L or B.** SEPTA's feed lists only a few L and B trips, as schedule
  placeholders, so they are left out. Regional Rail is in a separate feed and
  not covered yet.
- **Archive gaps.** A few days have long stretches with no snapshots (e.g.
  2026-10-21, 2026-09-11, 2026-05-29); see `coverage_by_day.csv`. A trip whose
  start falls in a gap is judged by the last status seen before it.
- The archive is run by Jarvus, not TFP. Issue #49's collector would give TFP
  its own copy.

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
