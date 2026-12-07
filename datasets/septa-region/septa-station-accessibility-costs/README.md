# SEPTA station accessibility project costs

**One-line summary:** What SEPTA's Regional Rail station accessibility projects have cost or are budgeted to cost, with the scope features that drive price, so anyone sizing the plan's accessibility goal has real comparisons.

## Source

- **Original source:** SEPTA FY2027 Budget Proposal (capital project sheets), the FY2020 Capital Program, the FY2026 Amended Budget unfunded list, and SEPTA news releases or local news for completed projects. Each row cites its own source.
- **Pulled on:** 2026-09-22 (re-listed 2026-12-01)
- **Geography:** SEPTA Regional Rail stations
- **Time period covered:** Projects completed 2015 to 2026 and budgeted through 2033

## Processing

Costs were copied from each source by hand and checked against the source. Nothing was adjusted for inflation, so rows from different years are not directly comparable. Rows mix three kinds of figure (see `cost_basis`): final costs, current SEPTA budget figures and SEPTA's unfunded estimates.

## Files

| File | Format | Description |
|---|---|---|
| `station_cost_comparables.csv` | CSV | 16 station projects with cost, scope flags and source |
| `septa_station_estimate_history.csv` | CSV | How SEPTA's budget figure for some stations changed by year (FY2019 to FY2027) |

## Columns

`station_cost_comparables.csv`: `station`, `line`, `status` (Complete, Programmed or Deferred), `cost_musd` ($ millions, as of `cost_year`), `cost_basis`, `cost_year`, `construction_years`, `full_high_platform` (the project builds full-length high platforms), `elevators_or_overpass`, `amtrak_shared`, `station_building_work`, `parking_in_scope`, `scope_notes`, `source`.

`septa_station_estimate_history.csv`: `station`, `line`, `project`, one `fy20xx` column per budget year (in $ millions), `fy27_status`, `notes`.

## What the numbers show

Among the 13 high-platform projects where elevators or an overpass are known to be in or out of scope:

| Scope | Projects | Median ($M) | Range ($M) |
|---|---|---|---|
| All 13 | 13 | 38.2 | 5.0 to 71.0 |
| Elevators or overpass in scope | 6 | 54.3 | 29.4 to 71.0 |
| Neither in scope | 7 | 26.5 | 5.0 to 48.7 |

Scope matters more than station count. A planning figure for "make every station accessible" would need to know which stations need an overpass or elevators, and that is not published for the stations still to do.

## Known gaps and caveats

- **Small sample, uneven bases.** 13 projects, in different years, built by different teams. The unfunded figures for Malvern and Marcus Hook are SEPTA estimates that rose sharply between budget years.
- **Not a price for Accelerate.** This does not estimate what the plan costs. It describes what comparable projects have cost.
- **Platform type today is stale.** SEPTA's public station layer was last edited in 2021 and missed some rebuilds, so it is not used here to count stations still needing work.
- **Projects at one station may be phased.** Villanova is Phase 2 of a larger project, and Ardmore's garage is a separate, unbudgeted phase.
- **Swarthmore** keeps its mini-high platform and funds only an accessible path, so it is a partial-accessibility benchmark.

## License

CC BY 4.0. Please credit Transit Forward Philly and SEPTA.
