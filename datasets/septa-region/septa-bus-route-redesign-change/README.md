# SEPTA bus route changes in the Aug 2026 redesign

**One-line summary:** For each SEPTA bus route, the number of trips on a matched Wednesday, Saturday and Sunday before (Fall 2025) and after (Fall 2026) the bus network redesign, next to the route's 2026 frequency marking and Council districts.

## Source

- **Original source:** the before/after results in [`analyses/septa-bus-network-redesign`](../../../analyses/septa-bus-network-redesign/), built from SEPTA GTFS releases `v202509141` and `v202608233`; and the [SEPTA bus routes](../septa-bus-routes/) dataset (GTFS `v202611010`)
- **Pulled on:** 2026-12-01 (joined; the underlying results were pulled in August 2026)
- **Geography:** Philadelphia-area SEPTA bus routes
- **Time period covered:** Wednesday Oct 15, 2025 vs Oct 14, 2026; Saturday Oct 18 vs Oct 17; Sunday Oct 19 vs Oct 18

## Processing

Joined on route number by [`pipelines/septa_bus_route_redesign_change/build.py`](../../../pipelines/septa_bus_route_redesign_change/build.py). Nothing was recalculated. Trips are distinct trips on the named date, resolved through the calendar files, not raw `trips.txt` rows.

## Files

| File | Format | Description |
|---|---|---|
| `septa-bus-route-redesign-change.csv` | CSV | One row per route in either source, 162 rows |

## Columns

| Column | Description |
|---|---|
| `route`, `name_2026` | Route number and its 2026 name. Blank name for routes retired before 2026 |
| `in_2026_bus_routes_file`, `in_redesign_comparison` | `true` or `false`: whether the route is in each source |
| `service_kind`, `septa_frequent_weekday`, `council_districts` | Copied from the bus routes dataset |
| `wed_`, `sat_`, `sun_` + `status` | `retained`, `added` or `removed` across the redesign |
| `*_trips_before`, `*_trips_after`, `*_trips_delta` | Trips on the matched date |

## Known gaps and caveats

- **Six routes were removed or merged:** 35, 47M, 62, 78, 80 and 89 retired; 106 merged into 105. They have no 2026 name or districts.
- **Ten 2026 routes are not in the comparison.** Trackless trolley routes 59, 66 and 75 were outside the comparison, which covered buses only. The rest are rail replacement buses and routes with no trips.
- **Trips are not frequency.** A route can keep its trips and still run at different times. Use the bus routes dataset for waits.
- **Routes 72 and 76** are new. 72 has 66 Wednesday trips and 76 has 69.

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
