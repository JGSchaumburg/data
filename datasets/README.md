# Datasets

Cleaned, documented datasets. Each dataset gets its own folder with its data files and a README based on [the template](../docs/dataset-template.md). Folders are grouped by geography. Small, human-reviewed record sets are stored as [gitsheets](../docs/gitsheets.md); large tables and map layers stay as CSV or GeoJSON.

## SEPTA region

| Dataset | Description | Format | Last updated |
|---|---|---|---|
| [SEPTA bus delay](septa-region/septa-bus-delay/) | Bus, trolley and Metro delay by route, stop, month and hour, Nov 2025 – Oct 2026 | CSV | 2026-10-15 |
| [SEPTA canceled trips](septa-region/septa-canceled-trips/) | Bus, trolley and Metro trips SEPTA marked canceled in its real-time feed, by route, direction and day, Jan – Dec 2026, with trips scheduled and archive coverage; also by House, Senate and Council district | CSV | 2026-12-17 |
| [SEPTA bus routes](septa-region/septa-bus-routes/) | 155 bus and trackless trolley routes with measured weekday, Saturday and Sunday frequency, SEPTA's frequent marking and the House, Senate and Council districts each crosses; route lines for mapping | CSV + GeoJSON | 2026-12-05 |
| [SEPTA GTFS releases](septa-region/septa-gtfs-releases/) | All 376 SEPTA schedule (GTFS) releases since 2015 with start date, publication date, and the zip's size and SHA-256 as GitHub records them; refreshed daily by an Actions workflow | CSV | 2026-12-05 |
| [SEPTA schedule history](septa-region/septa-schedule-history/) | Scheduled trips, headways and first and last trips for every SEPTA route in each of the 242 schedule versions since July 2015, measured on a Wednesday, Saturday and Sunday each; network-wide counts per version | CSV | 2026-12-05 |
| [SEPTA FY27 unfunded capital projects](septa-region/septa-fy27-unfunded-projects/) | 46 deferred or descoped projects, $2.04B, by county, ADA projects flagged | CSV | 2026-10-15 |
| [SEPTA Regional Rail stations](septa-region/septa-regional-rail-stations/) | 155 station rows with location, accessibility, amenities, ridership counts and SEPTA-assigned districts | CSV | 2026-11-10 |
| [Regional Rail stations by district](septa-region/regional-rail-station-districts/) | Each station placed in its PA House and Senate district, with 2025–26 member and 2026 seat status | CSV | 2026-11-10 |
| [SEPTA Accelerate: proposed service by station](septa-region/septa-accelerate-station-service/) | 231 Regional Rail and Metro stations with the frequency and accessibility the Accelerate plan proposes, in House, Senate and Council districts; trolley stops by district; a one-row-per-district summary | CSV | 2026-12-05 |
| [DVRPC long-range plan: SEPTA projects and costs](septa-region/dvrpc-lrp-septa-projects/) | 84 SEPTA projects in DVRPC's Connections 2050 update (39 funded, 45 unfunded) with scope and cost, revised by Amendment 1 | CSV | 2026-11-24 |
| [SEPTA bus route changes, Aug 2026 redesign](septa-region/septa-bus-route-redesign-change/) | Trips before and after the redesign on a matched Wednesday, Saturday and Sunday for each bus route, with the route's 2026 frequency marking and Council districts | CSV | 2026-12-01 |
| [SEPTA station accessibility project costs](septa-region/septa-station-accessibility-costs/) | 16 Regional Rail station projects with cost, scope features and year-by-year budget changes | CSV | 2026-12-01 |
| [DVRPC FFY2027 TIP projects](septa-region/dvrpc-pa-tip-ffy2027/) | 407 draft PA TIP projects (70 transit) placed in House and Senate districts | CSV | 2026-11-10 |

## Philadelphia

| Dataset | Description | Format | Last updated |
|---|---|---|---|
| [Student pass expansion](philadelphia/student-pass-expansion/) | Cost, enrollment, and utilization data behind SDP's $63.8M expansion estimate | CSV | 2026-11-10 |
| [SEPTA Key Advantage partners: summary](philadelphia/septa-key-advantage-summary/) | Employer partners on SEPTA's Sept 2026 Key Advantage list by size cohort, sector and council district; no partner named | CSV | 2026-11-13 |
| [Philadelphia City Council members](philadelphia/council-members/) | The 10 district and 7 at-large members, no party or titles | CSV | 2026-12-01 |

## Pennsylvania

| Dataset | Description | Format | Last updated |
|---|---|---|---|
| [PA legislators, 2025–26 session](pennsylvania/legislators-2025-2026/) | Fixed snapshot of 203 House and 50 Senate members (May 2026, plus two vacancies filled by October) | gitsheet | 2026-11-10 |
| [2026 election results](pennsylvania/election-2026-results/) | Winners of all 228 legislative races (203 House, 25 Senate), with prior incumbents and flips; unofficial | gitsheet | 2026-11-10 |
| [Transportation priorities, 2027–28](pennsylvania/transportation-priorities-2027-28/) | 20 scored concepts from the prioritization memo, with the 2025–26 bills that carry each | gitsheet | 2026-11-10 |
| [Transportation votes](pennsylvania/transportation-votes/) | 21 floor and committee roll calls on transit funding, bike lane and radar bills (2023–24 and 2025–26), with every member's vote | gitsheet + CSV | 2026-11-10 |
| [Boundaries](pennsylvania/boundaries/) | House and Senate districts, counties, municipalities, with census and permit facts | GeoJSON | 2026-11-10 |
