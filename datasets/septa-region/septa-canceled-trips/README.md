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
- **Geography:** SEPTA bus, trolley and Metro (M1). Not the L or B trains;
  the L1 and B1 owl buses are included (see caveats)
- **Time period covered:** 2026-01-05 to 2026-12-15, 345 service days

## Processing

Built by [`pipelines/septa_canceled_trips/`](../../../pipelines/septa_canceled_trips/),
which describes the method in full:

1. Every trip on the published schedule each day is checked against the feed.
2. A trip counts as **canceled** if the feed had it marked canceled 5 minutes
   after its scheduled start, still listed it that way within 30 minutes of
   the start, and never listed it running later. A trip marked canceled and
   then put back, before or after its start, is a **reversed cancellation**,
   counted separately.
3. From 2026-10-08 the feed says which day each trip belongs to. Before that,
   the day comes from the schedule: each stretch of the feed's status for a
   trip goes to the day whose scheduled start it began within 22 hours
   before (or 2 hours after). From October on, that rule picks SEPTA's own day
   for all 34,667 canceled runs of the feed's status.

Over the year: 4,311,657 trips scheduled, 122,205 canceled (2.8%), 22,803
cancellations reversed. Leaving out the storm days below, 2.4%.

**By district.** [`by_district.py`](../../../pipelines/septa_canceled_trips/by_district.py)
adds `route_day.csv` up by district. A bus route counts in every district its
line touches ([SEPTA bus routes](../septa-bus-routes/)); a trolley route counts
where it has a stop
([trolley stops by district](../septa-accelerate-station-service/)). All of a
route's trips count in each of its districts. Since 2026-08-23, Council
districts run from 2.9% canceled (District 7) to 3.9% (District 3).

## Files

| File | Rows | Description |
| --- | --- | --- |
| `route_day.csv` | 97,502 | Route × direction × day |
| `route_month.csv` | 1,936 | Route × month |
| `coverage_by_day.csv` | 345 | Network totals and archive coverage each day |
| `district_month.csv` | 1,080 | PA House, PA Senate and Philadelphia Council district × month |
| `district_summary.csv` | 90 | One row per district since the New Bus Network began (2026-08-23), with its three worst routes |

## Columns

`route`, `direction_id` and `district` are text (routes include `47M`, `T1`, `L1 OWL`).
In DuckDB use `read_csv(..., types = {'route': 'VARCHAR'})`, in pandas
`dtype={"route": str}`.

| Column | Type | Units | Description |
| --- | --- | --- | --- |
| `service_date` | date | | Service day; after-midnight trips count toward the day before |
| `month` | text | YYYY-MM | Month of the service day |
| `day_type` | text | | `weekday`, `saturday` or `sunday` by day of the week. On holidays `trips_scheduled` follows SEPTA's holiday schedule, but the label stays the weekday |
| `mode` | text | | `bus`, `trolley`, `trackless_trolley` or `metro`, from GTFS `route_type` |
| `route` | text | | Route as published in GTFS (`route_short_name`), upper-cased |
| `direction_id` | text | | GTFS direction, `0` or `1` |
| `chamber` | text | | `house`, `senate` or `council` |
| `district` | text | | District number |
| `routes` | integer | routes | Routes through the district with scheduled trips in the period |
| `first_day`, `last_day` | date | | Period `district_summary.csv` covers: 2026-08-23 to the latest day in the data |
| `worst_routes` | text | | Up to three routes through the district with the highest share canceled in the period, among routes with at least 500 scheduled trips |
| `days` | integer | days | Days the route had scheduled trips that month |
| `trips_scheduled` | integer | trips | Trips on the published schedule |
| `trips_in_feed` | integer | trips | Scheduled trips the feed listed at least once |
| `trips_canceled` | integer | trips | Trips marked canceled at their scheduled start |
| `pct_canceled` | number | percent | `trips_canceled` ÷ `trips_scheduled` × 100 |
| `cancellations_reversed` | integer | trips | Trips marked canceled and then put back, before or after their start |
| `polls` | integer | | Archive snapshots of the feed during the day (4 a.m. to 4 a.m.) |
| `minutes_collected` | integer | minutes | Minutes of that window with at least one snapshot, out of 1,440 (1,380 or 1,500 when clocks change overnight) |
| `longest_gap_minutes` | number | minutes | Longest stretch with no snapshot |
| `full_coverage` | boolean | | `false` when the longest gap is over 30 minutes; those days undercount cancellations |

## Known gaps and caveats

- **Canceled means SEPTA flagged it.** A bus that never showed up without being
  flagged is not counted. A scheduled trip the feed never listed (about 4% a
  day) is in `trips_scheduled` but not `trips_in_feed`; it may have run
  untracked, so don't read it as missed.
- **Storm days.** SEPTA suspended bus service for snow from the afternoon of
  2026-01-25 and the night of 2026-02-22, and brought routes back one by one
  over the next day or two. Share of trips canceled: 1/25 37%, 1/26 39%, 1/27
  23%, 2/22 10%, 2/23 59%. Leave these days out or call them out when
  comparing routes or months.
- **No L or B trains.** SEPTA's feed lists only a few L and B trips, as
  schedule placeholders, so routes L1, B1, B2 and B3 are left out. The L1 OWL
  and B1 OWL buses are included. Regional Rail is in a separate feed and not
  covered yet.
- **Archive gaps.** Four days have a gap of over 30 minutes in the archive:
  2026-02-27, 05-29, 09-11 and 10-21 (`full_coverage` is `false`). Trips due
  during a gap are often never seen, so those days undercount cancellations;
  on 10/21 only 65% of trips are in the feed. Leave them out when comparing.
  All four were on SEPTA's side and can't be filled in: the feed was up but
  empty on 2/27, 5/29 and 9/11, and down from the afternoon of 10/21 to the
  next morning (checked against the archive's raw files,
  [gtfs-realtime-archiver #77](https://github.com/JarvusInnovations/gtfs-realtime-archiver/issues/77)).
- **District numbers are for the routes, not the district.** A route that
  clips a district counts in full, and districts that share a route share its
  trips, so don't add districts together or read a number as service inside
  the district's lines.
- **Districts use today's routes.** Routes are placed where they run in the
  current schedule. Many changed on 2026-08-23, so in `district_month.csv`
  the months before September are approximate. Routes with no districts are
  left out, 3% of scheduled trips over the year: the M1, the routes that ended
  in August (35, 47M, 62, 78, 80, 89, 106) and the buses that stood in for
  trains and trolleys (M1 Bus, T5 Bus, T Bus, D1 Bus, D2 Bus and others), so
  districts on those lines miss the trips run as substitute buses. A route
  that leaves the schedule later will drop out of every month here.
- The archive is run by Jarvus. Issue #49's collector would give TFP its own
  copy.

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
