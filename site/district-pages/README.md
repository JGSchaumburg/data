# District pages

One page with three views, chosen by the address after the `#`:

- `#house`, `#senate`, `#council`: the list of districts, filtered by chamber, county, or a search for a district number or member name.
- `#house/182`: one district's page, with a "Download the one-pager" button that opens the print window (save as PDF).

The list also has a button to download the one-pagers for every district shown, as one PDF.

Districts with no station, route or project in the plan or on the unfunded list are left out.

## Files

| File | What it is |
|---|---|
| `index.html` | The page. No build step. |
| `data.js` | The numbers. Exported from the Capital Cut Map, not edited by hand. |
| `logo.jpg` | Transit Forward Philadelphia logo, used on the one-pager. |

## Where the numbers come from

`data.js` is a copy of the data inside the [Capital Cut Map](https://jgschaumburg.github.io/capital-cut-map/), with the map shapes left out. It was exported on the date in its `exported` field, and the pages match the map as of that date. One-pagers carry that date.

The map's build reads these datasets from this repo:

- [`septa-accelerate-station-service`](../../datasets/septa-region/septa-accelerate-station-service/): projects named in the plan, their cost sources, and the share of residents near frequent transit by district.
- [`regional-rail-station-districts`](../../datasets/septa-region/regional-rail-station-districts/): which district each Regional Rail station is in.
- [`septa-bus-routes`](../../datasets/septa-region/septa-bus-routes/): today's frequent bus routes.
- [`boundaries`](../../datasets/pennsylvania/boundaries/): PA House and Senate district lines.

It also uses sources outside the repo:

- SEPTA's "Unfunded List" (updated May 2026) for the 46 projects on hold. The same list is in [`septa-fy27-unfunded-projects`](../../datasets/septa-region/septa-fy27-unfunded-projects/).
- SEPTA's public GTFS (release v202611010) for station locations and accessibility.
- The City of Philadelphia's 2024 Council district lines.
- Seat holders from the PA General Assembly rosters, unofficial 2026 results, and the City Council roster. Compare [`legislators-2025-2026`](../../datasets/pennsylvania/legislators-2025-2026/), [`election-2026-results`](../../datasets/pennsylvania/election-2026-results/) and [`council-members`](../../datasets/philadelphia/council-members/).

## Known limits

- `data.js` is a snapshot. When the datasets or the map change, it has to be exported again from the map (`node data/export_district_pages.mjs <path to data.js>` in the map's source). Nothing in this repo rebuilds it yet.
- Making a one-pager loads two typefaces (Oswald, Public Sans) from Google Fonts so its PDFs match the ones the map makes. Nothing else comes from outside this folder.
- Three PA House districts (174, 195, 202) have only bus routes or plan projects, so the map's data has no county for them. The export sets them to Philadelphia by hand.
- The "See it on the map" links go to the Capital Cut Map at `jgschaumburg.github.io/capital-cut-map`, which also has the address lookup and the rider story form.
