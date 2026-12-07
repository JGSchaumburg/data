# SEPTA schedule history

**One-line summary:** How much service SEPTA scheduled on every bus, trolley, Metro and Regional Rail route, for each of the 242 schedule versions in force from July 2015 to now, measured on one Wednesday, Saturday and Sunday each. One row per version per route, plus one row per version of network-wide counts.

## Source

- **Original source:** SEPTA GTFS releases, [septadev/GTFS](https://github.com/septadev/GTFS/releases): the bus feed (`google_bus.zip`: bus, trackless trolley, trolley and Metro) and the rail feed (`google_rail.zip`: Regional Rail). Which releases exist, and the size and SHA-256 of each zip, come from [SEPTA GTFS releases](../septa-gtfs-releases/). The feeds themselves (about 20 MB each, 4.5 GB for this period) are not stored in this repo.
- **Frequent network:** SEPTA colors its weekday frequent routes red in GTFS (`route_color` EF3340), starting with the 2026 bus network redesign. See [SEPTA bus routes](../septa-bus-routes/) for SEPTA's definition.
- **Pulled on:** 2026-12-05 (versions from `v201901110` to `v202611220`) and 2026-12-06 (versions from `v20150720` to `v201812161`)
- **Geography:** SEPTA's bus, trackless trolley, trolley, Metro and Regional Rail routes
- **Time period covered:** schedules starting 2015-07-20 (SEPTA's first release on GitHub) through the version starting 2026-11-22

## Processing

Script: [`pipelines/septa_schedule_history/build.py`](../../../pipelines/septa_schedule_history/build.py) (standard library only).

- **Versions.** SEPTA often reissues a schedule under a new tag with the same start date (`v202611220`, then perhaps `v202611221`). For each start date, the last reissue published is used, so each version here is the schedule SEPTA last published for that date. A version is in force from its start date to the day before the next one starts (`days_in_force`).
- **Measured days.** Each version is measured on one Wednesday, Saturday and Sunday inside its own window, chosen so holidays and one-off changes are avoided where possible:
  - `clean_week` (147 versions): the first Monday-to-Sunday week in the window in which neither feed removes service on any day (no `calendar_dates.txt` row with `exception_type` 2). This is the rule the [SEPTA bus routes](../septa-bus-routes/) dataset uses, so the newest version here matches it.
  - `clean_day` (87): no such week fits, so each day is the first of its weekday in the window with no removal that day. The three days can come from different weeks.
  - `first_day` (8): at least one weekday has no removal-free day in the window (some short reissues remove a little service every day), so that day is the first of its weekday in the window.
  - A weekday that does not occur in the window at all is blank. That can only happen for the 49 versions in force under a week, often holiday patches; 193 versions were in force at least a week.
- **Frequency.** Measured as in [SEPTA bus routes](../septa-bus-routes/): for each route and direction, the trips whose first departure is between 7:00 and 19:00; average headway is 720 minutes divided by those trips; maximum gap is the longest wait in that window, counting from 7:00 to the first trip and from the last trip to 19:00. Each value is for the less frequent direction. Only directions with at least two trips in the window count. Daily trips, first and last departure count every trip of the day, both directions.
- **Routes.** Every route with at least one trip on a measured day, in both feeds. Routes listed in a feed with no trips on any measured day are left out.
- **School routes.** Routes numbered 400 to 499 are SEPTA's school trippers and run on school days only. They are flagged in `school_route` and left out of the network bus counts, which would otherwise swing by about 26 routes between summer and the school year. They first appear in the version starting 2022-12-12; earlier feeds have no routes numbered 400 to 499.
- **Whitespace.** Many older feeds pad header names and values with spaces (the rail feed's calendar files from 2016 to 2025, some bus files in 2020). Both are stripped. Three versions have no `calendar_dates.txt` in one feed; that is read as no exceptions.
- **Checked.** For `v202611220`, every Wednesday, Saturday and Sunday average headway and maximum gap, and the Frequent Red flag, match [SEPTA bus routes](../septa-bus-routes/) for all 149 routes with trips. Its 123 non-school bus routes are that dataset's 119 regular, 2 rail replacement and 2 overnight routes. Rerunning the script gives the same bytes.

## Files

| File | Format | Description |
|---|---|---|
| `septa-schedule-route-history.csv` | CSV | One row per version per route with trips on a measured day, 36,491 rows. About 6.9 MB |
| `septa-schedule-network-history.csv` | CSV | One row per version, 242 rows |

## Columns

`septa-schedule-route-history.csv`

| Column | Type | Units | Description |
|---|---|---|---|
| `tag` | text | | GTFS release tag, as in [SEPTA GTFS releases](../septa-gtfs-releases/) |
| `schedule_start` | date | | Date the version takes effect |
| `feed` | text | | `bus` (bus, trackless trolley, trolley, Metro) or `rail` (Regional Rail) |
| `mode` | text | | From GTFS `route_type`: `bus`, `trackless trolley`, `trolley`, `metro` or `regional rail` |
| `route_id` | text | | GTFS `route_id`. Not stable across the 2026 bus redesign; see caveats |
| `route` | text | | Route as riders see it (GTFS `route_short_name`, or `route_id` where blank) |
| `name` | text | | GTFS `route_long_name` |
| `route_color` | text | | GTFS `route_color`, upper case |
| `septa_frequent_red` | true/false | | `route_color` is SEPTA's Frequent Red (EF3340). Always false before the color was used |
| `school_route` | true/false | | A bus route numbered 400 to 499 |
| `wed_date`, `sat_date`, `sun_date` | date | | Day measured. Blank where the weekday does not occur while the version was in force |
| `wed_trips_7_19`, `sat_trips_7_19`, `sun_trips_7_19` | integer | trips | Trips starting 7:00 to 19:00 in the less frequent direction |
| `wed_avg_headway_min`, … | number | minutes | Average headway, 7:00 to 19:00, less frequent direction. Blank where no direction has two trips in the window |
| `wed_max_gap_min`, … | number | minutes | Longest wait, 7:00 to 19:00, less frequent direction. Blank as above |
| `wed_trips_day`, … | integer | trips | Every trip that day, both directions. Blank where the route had none |
| `wed_first`, `wed_last`, … | time | HH:MM | First and last departure that day. After-midnight trips show hours past 24, as in GTFS (`25:10`) |

All day columns are blank where that day was not measured or the route's feed has no calendar in force that day.

`septa-schedule-network-history.csv`

| Column | Type | Units | Description |
|---|---|---|---|
| `tag`, `schedule_start` | | | As above |
| `next_schedule_start` | date | | Start of the next version. Blank for the newest |
| `days_in_force` | integer | days | From `schedule_start` to the day before the next version, or to the end of the newest version's calendars |
| `measured_rule` | text | | `clean_week`, `clean_day` or `first_day`. See Processing |
| `wed_date`, `sat_date`, `sun_date` | date | | Days measured |
| `bus_routes_wed` | integer | routes | Bus and trackless trolley routes with trips on the Wednesday, school routes left out |
| `school_routes_wed` | integer | routes | School routes with trips on the Wednesday |
| `bus_trips_wed`, `bus_trips_sat`, `bus_trips_sun` | integer | trips | All trips that day on those bus and trackless trolley routes |
| `bus_routes_15min_wed` | integer | routes | Of those, routes averaging 15 minutes or better, 7:00 to 19:00, on the Wednesday |
| `bus_routes_15min_all_days` | integer | routes | Routes averaging 15 minutes or better on all three days measured |
| `bus_routes_frequent_red` | integer | routes | Routes colored Frequent Red. Blank before the color was used |
| `bus_routes_frequent_red_15min_wed` | integer | routes | Of those, routes averaging 15 minutes or better on the Wednesday |
| `metro_trolley_trips_wed` | integer | trips | All Metro and trolley trips on the Wednesday |
| `regional_rail_trips_wed` | integer | trips | All Regional Rail trips on the Wednesday |

A count is blank, not zero, where its day was not measured or its feed has no calendar in force that day.

## Known gaps and caveats

- **This is the schedule, not service delivered.** These are trips SEPTA published, not trips that ran. Missed trips, detours and operator shortages do not show. For how late buses actually ran, see [SEPTA bus delay](../septa-bus-delay/).
- **2020 feeds do not track the COVID service cuts well.** SEPTA's spring 2020 reductions were published irregularly. The bus feeds of `v202004262` and `v202005102` (in force 2020-04-26 to 2020-05-16) contain only part of the schedule: the main weekday service has no trips, so they show 930 bus trips on a Wednesday. From `v202005173` the feed shows close to the full pre-pandemic schedule while reduced service was still being run. Do not use 2020 rows to describe what ran that year.
- **Route IDs and numbers changed in the 2026 bus redesign.** SEPTA renumbered and redrew routes when the redesign took effect (the first version with Frequent Red colors starts 2026-08-23). A route number before and after is not necessarily the same route. Compare networks, not route numbers, across that date.
- **Trackless trolleys were typed as bus until mid-2023.** SEPTA gave Routes 59, 66 and 75 `route_type` 3 (bus) until `v202306281` (2023-06-28), and 11 (trackless trolley) from then on, so `mode` changes for them on that date. Both count as bus in the network columns.
- **Some zips carry a rail feed that does not cover the version's start.** In `v202508242` and `v202401030` the rail calendars begin after the measured Wednesday, so Regional Rail is blank, not zero, for those versions.
- **A version is the last reissue for its start date.** SEPTA has also replaced zips under the same tag (see [SEPTA GTFS releases](../septa-gtfs-releases/)). Each zip used here matched the size and, where GitHub recorded one (from June 2025), the SHA-256 in that dataset when it was downloaded (2026-12-05 or 2026-12-06). An earlier upload under the same tag may have differed.
- **One day of each kind per version.** A schedule can differ between weekdays (Fridays especially) and the measured day may fall in a week with unusual service despite the rules above. `measured_rule` and the dates say what was measured.
- **The measured window is 7:00 to 19:00,** narrower than SEPTA's Frequent Red definition (6 am to 9 pm), and an average headway can hide uneven spacing; check the maximum gap.
- **No school routes before December 2022.** Feeds before `v202212120` list no routes numbered 400 to 499, so school trips before then, if published, are part of regular routes and counted in the bus columns. `school_routes_wed` is 0 for those versions.
- **The Regional Rail schedule of 2017-05-28 to 2017-06-17 is missing.** SEPTA's release `v20170528` carries only a rail feed (`google_rail.zip`) and no full zip, so it is skipped. The previous version, `v20170423.1`, is then shown in force for 56 days, through 2017-06-17. Its values were measured on 2017-04-26 and describe that schedule, but the rail schedule SEPTA published for May 28 to June 17, 2017 is not in this dataset. This is the only schedule start date without a full feed.
- **Starts in July 2015,** SEPTA's first GTFS release on GitHub. Three releases have no feed zip and are skipped; see [SEPTA GTFS releases](../septa-gtfs-releases/). Two of them (`v202011140`, `v202104181`) are reissues of a start date that has another reissue with a zip, which is used instead.

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
