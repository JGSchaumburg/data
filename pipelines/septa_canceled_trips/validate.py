"""Sanity-check the published CSVs in datasets/septa-region/septa-canceled-trips/.

Run:      python validate.py
Needs:    duckdb (no working data; it reads only the committed CSVs)

Checks that every table has one row per key, that the counts are consistent
(canceled and listed trips never exceed scheduled ones), that the L and B are
left out, that the monthly and daily tables add up to the route-day table, and
that the district tables are consistent with it.
Run it after aggregate.py and by_district.py, before committing new data. It exits with an error
listing every failed check.
"""

import sys
from pathlib import Path

import duckdb

DATASET = Path(__file__).resolve().parents[2] / "datasets" / "septa-region" / "septa-canceled-trips"

KEYS = {
    "route_day.csv": "service_date, mode, route, direction_id",
    "route_month.csv": "month, mode, route",
    "coverage_by_day.csv": "service_date",
    "district_month.csv": "month, chamber, district",
    "district_summary.csv": "chamber, district",
}
MODES = {"bus", "trolley", "trackless_trolley", "metro"}
UNTRACKED_ROUTES = ("L1", "B1", "B2", "B3")


def main():
    con = duckdb.connect()
    failures = []

    def check(ok, message):
        print(("ok    " if ok else "FAIL  ") + message)
        if not ok:
            failures.append(message)

    for name, key in KEYS.items():
        types = {"route_day.csv": "{'route': 'VARCHAR', 'direction_id': 'VARCHAR'}",
                 "route_month.csv": "{'route': 'VARCHAR'}"}.get(name, "{}")
        con.execute(f"""CREATE TABLE "{name}" AS
                        SELECT * FROM read_csv('{DATASET / name}', sample_size = -1, types = {types})""")
        rows, unique = con.execute(f'SELECT count(*), count(DISTINCT ({key})) FROM "{name}"').fetchone()
        check(rows > 0, f"{name}: has rows ({rows:,})")
        check(rows == unique, f"{name}: one row per ({key})")
        reversed_ok = "" if name.startswith("district_") else "OR cancellations_reversed < 0"
        bad = con.execute(f"""
            SELECT count(*) FROM "{name}"
            WHERE trips_canceled < 0 OR trips_canceled > trips_scheduled {reversed_ok}""").fetchone()[0]
        check(bad == 0, f"{name}: 0 <= trips_canceled <= trips_scheduled")

    bad = con.execute(f"""
        SELECT count(*) FROM "route_day.csv"
        WHERE mode NOT IN ({', '.join(f"'{m}'" for m in sorted(MODES))})
           OR trips_in_feed > trips_scheduled OR trips_scheduled < 1""").fetchone()[0]
    check(bad == 0, "route_day.csv: modes known, 1 <= scheduled, in feed <= scheduled")

    untracked = con.execute(f"""
        SELECT count(*) FROM "route_day.csv"
        WHERE route IN ({', '.join(f"'{r}'" for r in UNTRACKED_ROUTES)})""").fetchone()[0]
    check(untracked == 0, "route_day.csv: no L or B train rows (L1 OWL and B1 OWL buses stay)")

    diff = con.execute("""
        SELECT count(*) FROM (
            SELECT strftime(service_date, '%Y-%m') AS month, mode, route,
                   count(DISTINCT service_date) AS days, sum(trips_scheduled) AS s,
                   sum(trips_canceled) AS c, sum(cancellations_reversed) AS r
            FROM "route_day.csv" GROUP BY ALL
            EXCEPT
            SELECT month, mode, route, days, trips_scheduled, trips_canceled, cancellations_reversed
            FROM "route_month.csv")""").fetchone()[0]
    check(diff == 0, "route_month.csv: matches route_day.csv summed by month")

    diff = con.execute("""
        SELECT count(*) FROM (
            SELECT service_date, sum(trips_scheduled), sum(trips_in_feed), sum(trips_canceled),
                   sum(cancellations_reversed)
            FROM "route_day.csv" GROUP BY ALL
            EXCEPT
            SELECT service_date, trips_scheduled, trips_in_feed, trips_canceled, cancellations_reversed
            FROM "coverage_by_day.csv")""").fetchone()[0]
    check(diff == 0, "coverage_by_day.csv: trip totals match route_day.csv")

    bad = con.execute("""
        SELECT count(*) FROM "coverage_by_day.csv"
        WHERE minutes_collected NOT BETWEEN 0 AND 1500 OR longest_gap_minutes < 0""").fetchone()[0]
    check(bad == 0, "coverage_by_day.csv: minutes_collected in 0-1500 (25-hour day when clocks fall back)")

    # A district can't have more trips than the whole network, and the summary
    # has to match the monthly table's districts.
    bad = con.execute("""
        SELECT count(*) FROM "district_month.csv" d
        JOIN (SELECT strftime(service_date, '%Y-%m') AS month, sum(trips_scheduled) AS s,
                     sum(trips_canceled) AS c FROM "route_day.csv" GROUP BY ALL) n USING (month)
        WHERE d.trips_scheduled > n.s OR d.trips_canceled > n.c OR d.routes < 1""").fetchone()[0]
    check(bad == 0, "district_month.csv: no district has more trips than the network that month")
    diff = con.execute("""
        SELECT count(*) FROM (
            (SELECT chamber, district FROM "district_summary.csv"
             EXCEPT SELECT chamber, district FROM "district_month.csv")
            UNION ALL
            (SELECT chamber, district FROM "district_month.csv"
             WHERE month = (SELECT max(month) FROM "district_month.csv")
             EXCEPT SELECT chamber, district FROM "district_summary.csv"))""").fetchone()[0]
    check(diff == 0, "district_summary.csv: same districts as the latest month of district_month.csv")
    bad = con.execute("""
        SELECT count(*) FROM "district_summary.csv"
        WHERE chamber NOT IN ('house', 'senate', 'council') OR first_day > last_day""").fetchone()[0]
    check(bad == 0, "district_summary.csv: chambers known, first_day <= last_day")
    # The summary starts partway through a month, so its totals have to fall
    # between the monthly table summed from that month and from the next one.
    bad = con.execute("""
        SELECT count(*) FROM "district_summary.csv" s
        JOIN (SELECT chamber, district,
                     sum(trips_scheduled) AS s_hi, sum(trips_canceled) AS c_hi,
                     sum(trips_scheduled) FILTER (WHERE month > f) AS s_lo,
                     sum(trips_canceled) FILTER (WHERE month > f) AS c_lo
              FROM "district_month.csv",
                   (SELECT strftime(min(first_day), '%Y-%m') AS f FROM "district_summary.csv")
              WHERE month >= f GROUP BY ALL) m USING (chamber, district)
        WHERE s.last_day <> (SELECT max(service_date) FROM "route_day.csv")
           OR s.trips_scheduled NOT BETWEEN m.s_lo AND m.s_hi
           OR s.trips_canceled NOT BETWEEN m.c_lo AND m.c_hi""").fetchone()[0]
    check(bad == 0, "district_summary.csv: ends on the latest day and fits district_month.csv")

    if failures:
        sys.exit(f"\n{len(failures)} check(s) failed.")
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
