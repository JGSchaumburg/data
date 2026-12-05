# School-trip routing

Rerunnable scripts for the school-trip travel times behind `school_trip_tiers.csv`, `within_1_5_miles.csv`, `walk_and_saving_bands.csv` and `zone_travel_times.csv` in the [dataset folder](../../../datasets/philadelphia/student-pass-expansion/). They rebuild the October 22, 2026 r5py run from its method notes, with corrected school locations; the dataset files come from this rerun. See [Compared with the October run](#compared-with-the-october-run).

These are estimated trip lengths from where residents of each home catchment live. They are not trips students take, and not ridership.

| Script | What it does |
|---|---|
| `prep.py` | Downloads the Geofabrik Pennsylvania OSM extract, checks its `.md5`, clips it to Philadelphia with osmium, unpacks the SEPTA GTFS snapshot, and builds the origins, catchment, school, flow and destination tables from the Philly School Data Explorer |
| `route.py` | r5py travel-time matrices, every populated 2020 block to every destination school: walk 4.8 and 4.0 km/h, walking-route distance, transit (driving is optional and off) |
| `summarize.py` | Spreads each home-catchment-to-school flow over the catchment's blocks and writes the dataset tables, plus per-school and per-catchment tables, with small-count suppression |
| `prefix_school_points.csv` | The eight 2025-26 school points the school data repo corrected on 2026-10-22, as they stood before the fix, for reproducing the October run |

Everything large (OSM, GTFS, matrices, per-trip allocations) goes in a data folder outside the repo. Nothing the scripts write is meant to be committed without review; every student count under 20 is suppressed anyway.

## Requirements

- [uv](https://docs.astral.sh/uv/), Java 21 (for R5), `osmium` (`brew install osmium-tool`)
- A checkout of the [Philly School Data Explorer](https://github.com/jongeeting/philly-school-data-explorer) with `core/` and `raw/census_blocks_2020/` built (read-only here)
- SEPTA GTFS snapshot `v202608233.zip` (fall 2026; holds `google_bus.zip` and `google_rail.zip`; the rail calendar ends 2026-10-17, so the run date is Wednesday 2026-10-14)

## Run

From this folder, with `DATA` a folder outside any repo:

```bash
DATA=~/projects/student-pass-routing-data
SCHOOLS=/path/to/philly-school-data-explorer
export JAVA_HOME=/path/to/jdk-21
RUN="uv run --no-project --with r5py --with geopandas --with pyarrow python -I"

$RUN prep.py --data-dir $DATA --school-repo $SCHOOLS --gtfs-zip /path/to/v202608233.zip
$RUN route.py --data-dir $DATA
$RUN summarize.py --data-dir $DATA --compare ../../../datasets/philadelphia/student-pass-expansion
```

Tables land in `$DATA/summaries/` (`--out` to change). Add `--drive` to `route.py` for free-flow driving times; no dataset figure uses them.

To reproduce the October points, rebuild the inputs with the pre-fix points; `route.py` then routes only the eight changed points, and the summary goes to its own folder:

```bash
$RUN prep.py --data-dir $DATA --school-repo $SCHOOLS --steps inputs --location-overrides prefix_school_points.csv
$RUN route.py --data-dir $DATA
$RUN summarize.py --data-dir $DATA --out $DATA/summaries_prefix --compare ../../../datasets/philadelphia/student-pass-expansion
$RUN prep.py --data-dir $DATA --school-repo $SCHOOLS --steps inputs   # back to the current points
```

If the school data sits on an external drive that throws "Illegal byte sequence" errors, retry; the scripts read it only in `prep.py --steps inputs`.

## Runtime

Measured on an 8-core Mac with 8 GB of memory (6 routing threads, 4 GB Java heap), November 2026:

| Step | Time |
|---|---|
| `prep.py` network: download (about 340 MB at the speed Geofabrik gave us), md5, clip, GTFS | 17 minutes, almost all download |
| `prep.py` inputs | under 1 minute |
| `route.py` walk 4.8 km/h | 14 minutes |
| `route.py` walk 4.0 km/h | 9 minutes |
| `route.py` walking-route distance | 7 minutes |
| `route.py` transit | 63 minutes |
| `summarize.py` | under 1 minute |

`route.py` totals about 1.5 hours for 14,549 blocks x 319 schools. R5's time per block barely depends on the number of schools, so routing only a few moved points still takes most of that (walk 4.8 km/h took 10 minutes for 8 points). Finished chunks are kept: rerunning `route.py` after an interruption resumes. Timings are appended to `$DATA/logs/route_timing.csv`.

## Method

Settings match the October run:

- **Origins:** populated 2020 census blocks (14,549; 1,603,797 people), one interior point each, weighted by total population. A block belongs to a catchment when its point is inside the 2024-25 boundary.
- **Destinations:** each school's 2025-26 point (`school_year_attr`, sy = 2026), for every middle and high school catchment school and every school with grade 5-12 students on October 1, 2025 (319 schools). Destination ids carry the point, so a moved school is routed again.
- **Date and times:** Wednesday 2026-10-14, departure 7:00 with a 60-minute window. Transit is the median over departures (90th percentile kept); walking legs at 4.8 km/h; all SEPTA modes. Walking 4.8 km/h (3 mph) and 4.0 km/h (2.5 mph). Walking-route distance is a 1.2 km/h walk run, minutes x 20 m. Caps: 75 minutes walking (and driving), 90 transit, 180 for the distance run; NaN means over the cap.
- **Flows:** 2025-26 catchment retention flows, spread over the home catchment's blocks by population and scaled by the school's share of October 1 enrollment in grades 7-12 (or 5-6). Home catchment level, first one the catchment school has:

  | Grades | School attended | Catchment tried |
  |---|---|---|
  | 7-12 | middle, K-8 | MS, ES, HS |
  | 7-12 | high, 6-12, K-12 | HS, MS, ES |
  | 5-6 | elementary | ES, MS, HS |
  | 5-6 | K-8, middle, 6-12, K-12 | MS, ES, HS |

  School level comes from grades served (K-4 counts as elementary grades). Cyber charters, placeholder schools without a location, unplaced addresses and catchment schools without a 2024-25 boundary are separate lines in `separate_lines.csv`, which ties to the flow total. A sector with under 20 students in a grade band (contracted alternative schools in grades 5-6) is also a separate line.
- **Tiers:** low = walk over 45 minutes and transit saves 15 or more; medium = over 30 and 10 or more; high = over 20 and 5 or more. A walk over the cap counts as over every threshold; transit over its cap counts as no saving. The 4.0 km/h tiers compare that walk with the same transit times (walking legs at 4.8 km/h).
- **Within 1.5 miles:** straight line (block point to school point) of 2,414 m or less, and walking route of 2,414 m or less. The denominator is every routed student.
- **Part A zones:** for each MS and HS catchment, populated blocks in the catchment within 1.5 miles of the school by straight line; population-weighted median and 90th percentile (lower weighted quantile) and maximum (blocks of 10 or more people) per zone, then the median across catchments. `catchment_zones.csv` also has the walking-route zones.
- **Suppression:** every student count under 20 is blank, with complementary suppression across every additive relation in the outputs (groups adding to totals, cumulative tiers and their steps, 4.0 vs 4.8 km/h tiers, within and beyond 1.5 miles, straight line vs walking route, schools adding to levels and sectors, separate lines adding to the flow total). Per-school travel-time medians are blank for schools with under 20 estimated students. Zero counts are shown.

## Compared with the October run

`summarize.py --compare` writes `comparison.csv`, every value in the dataset folder next to the rerun's. Before the dataset was updated from this rerun, the comparison against the October figures (2026-11-23 rerun, current school points, OSM extract of 2026-11-22) gave:

- **Same:** every routed total (82,806 grade 7-12 and 27,514 grade 5-6 students), every separate line, the part A zone medians (one maximum differs by half a minute), and every grade 5-6 figure for elementary, middle, 6-12 and K-12 schools.
- **Different, by up to 2 percentage points:** K-8 schools and, through them, the citywide figures. Grade 7-12 tiers are 38,412 / 47,298 / 55,128 against the October 38,665 / 47,625 / 55,466; grade 5-6 tiers 7,098 / 9,279 / 11,341 against 7,285 / 9,539 / 11,618. Within 1.5 miles: 45.1% and 37.2% for grades 7-12 against 44.8% and 36.9%.
- **Why:** on 2026-10-22, after the October run, the school data repo corrected eight 2025-26 school points that were stale (`corrections/school_location.csv`): four K-8 schools (KIPP Philadelphia Charter, Keystone Academy Charter, Thomas Holme, Robert B. Pollock), KIPP West Philadelphia Charter, YouthBuild Philadelphia Charter, Excel Middle Years Academy and The Fortis Program. With their old points, walks over 45 minutes to those schools rise by about 290 grade 7-12 and 220 grade 5-6 students, and walks under 20 minutes fall by about 240 and 200: the size and direction of the differences above. `prefix_school_points.csv` holds the old points to rerun the October figures exactly.
- **Definitions:** the October grade 7-12 within-1.5-miles denominators left out 196 students whose block had neither a walk nor a transit time within the caps, and rounded to 10; the rerun uses every routed student. Grade 5-6 middle and K-12 group totals differ by 4 and 1 students from the October ones.
