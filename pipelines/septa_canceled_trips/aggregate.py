"""Count SEPTA's canceled bus, trolley and Metro trips by route and day.

Source:   $TFP_DATA_DIR/septa_canceled_trips/{trips,polls}/  (from fetch.py)
          $TFP_DATA_DIR/septa_gtfs/                           (from ../septa_gtfs_archive:
              trips_index.parquet plus each version's calendar files)
Produces: $TFP_DATA_DIR/septa_canceled_trips/trip_days.parquet (one row per scheduled trip per day)
          datasets/septa-region/septa-canceled-trips/*.csv     (committed to the repo)
Run:      python ../septa_gtfs_archive/fetch.py 2025-12-20 2026-12-16
          python aggregate.py

Every trip on the published schedule for a day gets a window from 22 hours
before its scheduled start to 2 hours after. SEPTA lists a trip about 45
minutes before it starts, posts most cancellations a few hours ahead, and
drops the trip about an hour after it was due, so the window holds one day's
trip and never overlaps the same trip_id on the next day. (Until mid-November
2026 the feed gave no start_date, so the day has to come from the schedule.)

A trip counts as canceled if the feed had it marked canceled at its scheduled
start. Trips marked canceled and put back before then are counted separately
as "cancellations reversed", not as canceled. A trip the feed never
listed is "not in feed", which is not the same as missed: it may have run
untracked.

Scheduled trips come from the GTFS version in force that day (the latest one
that took effect on or before it), using its calendars. Holidays are counted
as the weekday they fall on.

A service day is summarized only when the archive has the files for the day
before, the day and the day after.
"""

import csv
import os
import shutil
from datetime import date, timedelta
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "datasets" / "septa-region" / "septa-canceled-trips"
MEMORY_LIMIT = os.environ.get("TFP_MEMORY_LIMIT", "3GB")
THREADS = int(os.environ.get("TFP_THREADS", "2"))
CANCELED = 3
WINDOW_BEFORE_HOURS = 22
UNTRACKED_ROUTES = ("L1", "B1", "B2", "B3")
WINDOW_AFTER_HOURS = 2

MODES = """
    CASE route_type WHEN '3' THEN 'bus' WHEN '0' THEN 'trolley'
                    WHEN '1' THEN 'metro' WHEN '2' THEN 'rail'
                    WHEN '11' THEN 'trackless_trolley' ELSE 'other' END
"""
DOW = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def data_dir():
    path = os.environ.get("TFP_DATA_DIR")
    if not path:
        raise SystemExit("Set TFP_DATA_DIR to the folder fetch.py wrote to.")
    return Path(path)


def natural(col):
    """Sort route names like 2, 10, 103, G1, T4 in reading order."""
    return f"try_cast(regexp_extract({col}, '^[0-9]+') AS INTEGER) NULLS LAST, {col}"


def read_csv_rows(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def active_services(cal, cdates, d):
    ds = d.strftime("%Y%m%d")
    s = {c["service_id"] for c in cal
         if c[DOW[d.weekday()]] == "1" and c["start_date"] <= ds <= c["end_date"]}
    for x in cdates:
        if x["date"] == ds:
            (s.add if x["exception_type"] == "1" else s.discard)(x["service_id"])
    return s


def service_calendar(con, gtfs, days):
    """(service_date, feed_version, service_id) for every service running each day."""
    versions = con.execute(f"""
        SELECT DISTINCT feed_version, feed_effective FROM '{gtfs}/trips_index.parquet'
        WHERE feed = 'bus' ORDER BY feed_effective, feed_version""").fetchall()
    cache, rows = {}, []
    for d in days:
        # The version in force: latest start date on or before d, and the latest
        # tag among several issued for that date.
        tag = max((v for v, eff in versions if eff <= d), default=None,
                  key=lambda v: (dict(versions)[v], v))
        if tag is None:
            continue
        if tag not in cache:
            feed = gtfs / tag / "bus"
            cache[tag] = (read_csv_rows(feed / "calendar.txt"),
                          read_csv_rows(feed / "calendar_dates.txt"))
        rows += [(d, tag, s) for s in active_services(*cache[tag], d)]
    con.execute("CREATE TEMP TABLE running (service_date DATE, feed_version VARCHAR, service_id VARCHAR)")
    con.executemany("INSERT INTO running VALUES (?, ?, ?)", rows)


def main():
    base = data_dir()
    root, gtfs = base / "septa_canceled_trips", base / "septa_gtfs"
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{MEMORY_LIMIT}'")
    con.execute(f"SET threads = {THREADS}")
    con.execute(f"SET temp_directory = '{root / 'duckdb_tmp'}'")
    con.execute("SET TimeZone = 'America/New_York'")

    files = sorted(date.fromisoformat(p.stem.split("=")[1]) for p in (root / "trips").glob("date=*.parquet"))
    have = set(files)
    # A trip's window runs from 22 hours before its scheduled start to 2 hours
    # after, so a service day needs the archive files for the day before, the
    # day itself and the day after (each file is 7 p.m. to 7 p.m. Eastern).
    days = [d for d in files if {d - timedelta(days=1), d + timedelta(days=1)} <= have]
    if not days:
        raise SystemExit("No complete service days yet: run fetch.py first.")
    print(f"{len(days)} complete service days, {days[0]} to {days[-1]}")
    con.execute("CREATE TEMP TABLE days (service_date DATE)")
    con.executemany("INSERT INTO days VALUES (?)", [(d,) for d in days])
    service_calendar(con, gtfs, days)

    # Every scheduled trip on every complete day, with its window.
    con.execute(f"""
        CREATE TEMP TABLE scheduled_trips AS
        SELECT r.service_date, t.trip_id, t.feed_version, upper(t.route_short_name) AS route,
               {MODES} AS mode, t.direction_id, s.scheduled_start,
               s.scheduled_start - INTERVAL {WINDOW_BEFORE_HOURS} HOUR AS win_start,
               s.scheduled_start + INTERVAL {WINDOW_AFTER_HOURS} HOUR AS win_end
        FROM running r
        JOIN '{gtfs}/trips_index.parquet' t
          ON t.feed = 'bus' AND t.feed_version = r.feed_version AND t.service_id = r.service_id,
        LATERAL (SELECT r.service_date::TIMESTAMPTZ
                   + to_seconds(CAST(split_part(t.first_departure, ':', 1) AS INTEGER) * 3600
                                + CAST(split_part(t.first_departure, ':', 2) AS INTEGER) * 60
                                + CAST(split_part(t.first_departure, ':', 3) AS INTEGER))
                   AS scheduled_start) s""")
    con.execute(f"""
        CREATE TEMP TABLE segments AS
        SELECT * FROM read_parquet('{root}/trips/*.parquet')""")
    # Each status segment belongs to the scheduled trip whose window it overlaps.
    con.execute("""
        CREATE TEMP TABLE matched AS
        SELECT o.service_date, o.trip_id, g.status, g.start_date_rt, g.polls,
               greatest(g.seg_start, o.win_start) AS seg_start,
               least(g.seg_end, o.win_end) AS seg_end
        FROM segments g JOIN scheduled_trips o
          ON g.trip_id = o.trip_id AND g.seg_start <= o.win_end AND g.seg_end >= o.win_start""")

    trip_days = root / "trip_days.parquet"
    con.execute(f"""
        COPY (
            SELECT o.service_date, o.trip_id, o.feed_version, o.route, o.mode, o.direction_id,
                   o.scheduled_start,
                   count(m.trip_id) > 0 AS in_feed,
                   -- status as of the scheduled start: the last segment that began by
                   -- then, or failing that the first one after
                   coalesce(arg_max(m.status, m.seg_start) FILTER (WHERE m.seg_start <= o.scheduled_start),
                            arg_min(m.status, m.seg_start)) AS status_at_start,
                   min(m.seg_start) FILTER (WHERE m.status = {CANCELED}
                                              AND m.seg_start <= o.scheduled_start) AS first_canceled
            FROM scheduled_trips o
            LEFT JOIN matched m USING (service_date, trip_id)
            GROUP BY ALL
        ) TO '{trip_days}' (FORMAT parquet)""")

    # Check against SEPTA's own start_date, which the feed carries from
    # mid-November 2026: the same status-at-start rule, using only polls whose
    # start_date is that day, should give the same answer as the window.
    agree, total = con.execute(f"""
        WITH own AS (
            SELECT g.start_date_rt AS service_date, g.trip_id,
                   coalesce(arg_max(g.status, g.seg_start) FILTER (WHERE g.seg_start <= o.scheduled_start),
                            arg_min(g.status, g.seg_start)) AS status_rt
            FROM segments g JOIN scheduled_trips o
              ON o.trip_id = g.trip_id AND o.service_date = g.start_date_rt
            GROUP BY ALL
        )
        SELECT count(*) FILTER (WHERE (status_rt = {CANCELED}) = (status_at_start = {CANCELED})),
               count(*)
        FROM own JOIN '{trip_days}' USING (service_date, trip_id) WHERE in_feed""").fetchone()
    if total:
        print(f"canceled or not: window agrees with SEPTA's start_date on {agree:,} of {total:,} trips")
    unmatched, seen = con.execute("""
        SELECT count(DISTINCT trip_id) FILTER (WHERE trip_id NOT IN (SELECT trip_id FROM matched)),
               count(DISTINCT trip_id)
        FROM segments
        WHERE seg_start >= (SELECT min(win_start) FROM scheduled_trips) + INTERVAL 1 DAY
          AND seg_end <= (SELECT max(scheduled_start) FROM scheduled_trips)""").fetchone()
    print(f"{unmatched:,} of {seen:,} trip_ids listed during the period matched no scheduled trip")

    con.execute(f"""
        CREATE TEMP TABLE route_days AS
        SELECT service_date, mode, route, direction_id,
               count(*) AS trips_scheduled,
               count(*) FILTER (WHERE in_feed) AS trips_in_feed,
               count(*) FILTER (WHERE status_at_start = {CANCELED}) AS trips_canceled,
               count(*) FILTER (WHERE first_canceled IS NOT NULL AND status_at_start <> {CANCELED})
                   AS cancellations_reversed
        FROM '{trip_days}' GROUP BY ALL""")
    # The L and B have no real tracking in this feed: SEPTA lists only a few of
    # their trips, as schedule placeholders, so "not canceled" would mean
    # nothing for them. Routes the feed never lists are dropped for the same
    # reason.
    con.execute(f"""
        DELETE FROM route_days WHERE route IN ({", ".join(f"'{r}'" for r in UNTRACKED_ROUTES)})
           OR route IN (SELECT route FROM route_days GROUP BY route HAVING sum(trips_in_feed) = 0)""")

    day_type = """CASE dayofweek(service_date) WHEN 0 THEN 'sunday' WHEN 6 THEN 'saturday'
                  ELSE 'weekday' END"""
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR / "tmp", ignore_errors=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def write(name, sql):
        con.execute(f"COPY ({sql}) TO '{OUT_DIR / name}' (HEADER, DELIMITER ',')")
        n = con.execute(f"SELECT count(*) FROM read_csv('{OUT_DIR / name}')").fetchone()[0]
        print(f"wrote {name}: {n:,} rows")

    write("route_day.csv", f"""
        SELECT service_date, {day_type} AS day_type, mode, route, direction_id,
               trips_scheduled, trips_in_feed, trips_canceled, cancellations_reversed
        FROM route_days
        ORDER BY service_date, mode, {natural('route')}, direction_id""")

    write("route_month.csv", f"""
        SELECT * FROM (
        SELECT strftime(service_date, '%Y-%m') AS month, mode, route,
               count(DISTINCT service_date) AS days,
               sum(trips_scheduled) AS trips_scheduled,
               sum(trips_canceled) AS trips_canceled,
               round(100.0 * sum(trips_canceled) / nullif(sum(trips_scheduled), 0), 2)
                   AS pct_canceled,
               sum(cancellations_reversed) AS cancellations_reversed
        FROM read_csv('{OUT_DIR / "route_day.csv"}', types = {{'route': 'VARCHAR'}})
        GROUP BY ALL) ORDER BY month, mode, {natural('route')}""")

    # Collection gaps over each service day's window, 4 a.m. to 4 a.m. Eastern.
    write("coverage_by_day.csv", f"""
        WITH polls AS (
            SELECT DISTINCT fetch_timestamp AS t FROM read_parquet('{root}/polls/*.parquet')
        ),
        windowed AS (
            SELECT d.service_date, p.t,
                   date_diff('second', lag(p.t) OVER (PARTITION BY d.service_date ORDER BY p.t), p.t) AS gap_s
            FROM days d JOIN polls p
              ON p.t >= d.service_date + INTERVAL 4 HOUR
             AND p.t <  d.service_date + INTERVAL 28 HOUR
        ),
        cov AS (
            SELECT service_date, count(*) AS polls,
                   count(DISTINCT date_trunc('minute', t)) AS minutes_collected,
                   round(coalesce(max(gap_s), 86400) / 60.0, 1) AS longest_gap_minutes
            FROM windowed GROUP BY ALL
        ),
        trips AS (
            SELECT service_date, sum(trips_scheduled) AS trips_scheduled,
                   sum(trips_in_feed) AS trips_in_feed, sum(trips_canceled) AS trips_canceled,
                   sum(cancellations_reversed) AS cancellations_reversed
            FROM route_days GROUP BY ALL
        )
        SELECT d.service_date, {day_type} AS day_type,
               coalesce(polls, 0) AS polls, coalesce(minutes_collected, 0) AS minutes_collected,
               coalesce(longest_gap_minutes, 1440) AS longest_gap_minutes,
               trips_scheduled, trips_in_feed, trips_canceled, cancellations_reversed
        FROM days d LEFT JOIN cov USING (service_date) LEFT JOIN trips USING (service_date)
        ORDER BY service_date""")


if __name__ == "__main__":
    main()
