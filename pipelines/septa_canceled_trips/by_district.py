"""Add up SEPTA's canceled trips by PA House, PA Senate and Philadelphia Council district.

Source:   datasets/septa-region/septa-canceled-trips/route_day.csv   (from aggregate.py)
          datasets/septa-region/septa-bus-routes/septa-bus-routes.csv
              (districts each bus and trackless trolley route runs through)
          datasets/septa-region/septa-accelerate-station-service/septa-accelerate-trolley-stops-by-district.csv
              (districts where each trolley route has a stop)
Produces: datasets/septa-region/septa-canceled-trips/district_month.csv
          datasets/septa-region/septa-canceled-trips/district_summary.csv
Run:      python by_district.py
Needs:    duckdb (no working data; it reads only files committed to the repo)

A route counts in every district it runs through, and all of its trips count
there, not only the part inside the district. So a district's number is "trips
on the routes that serve this district", and districts that share a route share
its trips. Don't add districts together.

Routes are placed by where they run in the current schedule. SEPTA's New Bus
Network changed many routes on 2026-08-23, so months before that use today's
paths for routes that ran differently then. district_summary.csv covers only
the days since the change.
"""

from pathlib import Path

import duckdb

DATASETS = Path(__file__).resolve().parents[2] / "datasets" / "septa-region"
OUT_DIR = DATASETS / "septa-canceled-trips"
BUS_ROUTES = DATASETS / "septa-bus-routes" / "septa-bus-routes.csv"
TROLLEY_STOPS = (DATASETS / "septa-accelerate-station-service"
                 / "septa-accelerate-trolley-stops-by-district.csv")
# First day of the New Bus Network: the first day Routes 72 and 76 ran and the
# day after Routes 35, 47M, 89 and 106 last ran in route_day.csv.
NETWORK_START = "2026-08-23"
# A route needs this many scheduled trips in the period to be named as one of
# a district's worst, so a school tripper with a handful of trips can't top it.
WORST_MIN_TRIPS = 500
WORST_ROUTES = 3


def natural(col):
    return f"try_cast({col} AS INTEGER) NULLS LAST, {col}"


def main():
    con = duckdb.connect()
    con.execute(f"""
        CREATE TABLE route_day AS
        SELECT * FROM read_csv('{OUT_DIR / "route_day.csv"}', sample_size = -1,
                               types = {{'route': 'VARCHAR', 'direction_id': 'VARCHAR'}})""")
    # One row per route and district. Buses: every district the route's line
    # touches. Trolleys: every district where the route has a stop.
    con.execute(f"""
        CREATE TABLE route_district AS
        SELECT DISTINCT upper(route) AS route, chamber, trim(district) AS district
        FROM (
            SELECT route, 'house' AS chamber, unnest(string_split(house_districts, ';')) AS district
            FROM read_csv('{BUS_ROUTES}', all_varchar = true) WHERE house_districts IS NOT NULL
            UNION ALL
            SELECT route, 'senate', unnest(string_split(senate_districts, ';'))
            FROM read_csv('{BUS_ROUTES}', all_varchar = true) WHERE senate_districts IS NOT NULL
            UNION ALL
            SELECT route, 'council', unnest(string_split(council_districts, ';'))
            FROM read_csv('{BUS_ROUTES}', all_varchar = true) WHERE council_districts IS NOT NULL
            UNION ALL
            SELECT route, chamber, district FROM read_csv('{TROLLEY_STOPS}', all_varchar = true)
        )""")

    placed, total, routes = con.execute("""
        SELECT sum(trips_scheduled) FILTER (WHERE route IN (SELECT route FROM route_district)),
               sum(trips_scheduled),
               list(DISTINCT route ORDER BY route)
                   FILTER (WHERE route NOT IN (SELECT route FROM route_district))
        FROM route_day""").fetchone()
    print(f"{placed:,} of {total:,} scheduled trips ({100 * placed / total:.1f}%) are on routes "
          f"with districts. Left out: {', '.join(routes)}")

    def write(name, sql):
        con.execute(f"COPY ({sql}) TO '{OUT_DIR / name}' (HEADER, DELIMITER ',')")
        n = con.execute(f"SELECT count(*) FROM read_csv('{OUT_DIR / name}')").fetchone()[0]
        print(f"wrote {name}: {n:,} rows")

    order = f"CASE chamber WHEN 'house' THEN 1 WHEN 'senate' THEN 2 ELSE 3 END, {natural('district')}"
    write("district_month.csv", f"""
        SELECT * FROM (
            SELECT strftime(service_date, '%Y-%m') AS month, chamber, district,
                   count(DISTINCT route) AS routes,
                   sum(trips_scheduled) AS trips_scheduled,
                   sum(trips_canceled) AS trips_canceled,
                   round(100.0 * sum(trips_canceled) / sum(trips_scheduled), 2) AS pct_canceled
            FROM route_day JOIN route_district USING (route)
            GROUP BY ALL
        ) ORDER BY month, {order}""")

    write("district_summary.csv", f"""
        WITH per_route AS (
            SELECT chamber, district, route,
                   sum(trips_scheduled) AS scheduled, sum(trips_canceled) AS canceled,
                   round(100.0 * sum(trips_canceled) / sum(trips_scheduled), 1) AS pct
            FROM route_day JOIN route_district USING (route)
            WHERE service_date >= DATE '{NETWORK_START}'
            GROUP BY ALL
        ),
        worst AS (
            SELECT chamber, district,
                   string_agg(route || ' (' || pct || '%)', '; ' ORDER BY pct DESC, route) AS worst_routes
            FROM (SELECT * FROM per_route WHERE scheduled >= {WORST_MIN_TRIPS} AND canceled > 0
                  QUALIFY row_number() OVER (PARTITION BY chamber, district
                                             ORDER BY pct DESC, route) <= {WORST_ROUTES})
            GROUP BY ALL
        )
        SELECT chamber, district,
               (SELECT min(service_date) FROM route_day WHERE service_date >= DATE '{NETWORK_START}')
                   AS first_day,
               (SELECT max(service_date) FROM route_day) AS last_day,
               count(*) AS routes, sum(scheduled) AS trips_scheduled, sum(canceled) AS trips_canceled,
               round(100.0 * sum(canceled) / sum(scheduled), 2) AS pct_canceled,
               any_value(worst_routes) AS worst_routes
        FROM per_route LEFT JOIN worst USING (chamber, district)
        GROUP BY chamber, district
        ORDER BY {order}""")


if __name__ == "__main__":
    main()
