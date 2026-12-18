"""Download SEPTA's archived trip updates and keep when each trip was canceled.

Source:   gtfsrt.io's public archive of SEPTA's bus, trolley and Metro trip
          updates feed (https://www3.septa.org/gtfsrt/septa-pa-us/Trip/rtTripUpdates.pb),
          polled about every 20 seconds since 2026-01-04. One Parquet file per
          UTC day, read straight from the public bucket:
          https://storage.googleapis.com/parquet.gtfsrt.io/trip_updates/date=<day>/base64url=<feed URL, base64url>/data.parquet
Produces: $TFP_DATA_DIR/septa_canceled_trips/trips/date=<day>.parquet
              one row per status segment: an unbroken stretch of polls in
              which a trip_id had the same status (scheduled or canceled) and
              start_date
          $TFP_DATA_DIR/septa_canceled_trips/polls/date=<day>.parquet
              every poll time in that file, to measure gaps in collection
Run:      python fetch.py 2026-01-04 2026-12-16
          (first and last archive day; each takes about 30 seconds)

Days already downloaded are skipped, so rerunning only fetches new ones. A day
missing from the archive is reported and skipped.

Each archive file covers 7 p.m. to 7 p.m. Eastern (midnight to midnight UTC).
Before 2026-10-08 the feed gave no start_date, so a segment is not tied to a
service day here; aggregate.py does that.
"""

import base64
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

FEED_URL = "https://www3.septa.org/gtfsrt/septa-pa-us/Trip/rtTripUpdates.pb"
ARCHIVE = ("https://storage.googleapis.com/parquet.gtfsrt.io/trip_updates/"
           "date={day}/base64url={b64}/data.parquet")
MEMORY_LIMIT = os.environ.get("TFP_MEMORY_LIMIT", "3GB")
THREADS = int(os.environ.get("TFP_THREADS", "2"))
SEGMENT_GAP_MINUTES = 10
CANCELED = 3  # GTFS-realtime TripDescriptor.ScheduleRelationship.CANCELED


def data_dir():
    path = os.environ.get("TFP_DATA_DIR")
    if not path:
        raise SystemExit("Set TFP_DATA_DIR to a folder for working data.")
    return Path(path) / "septa_canceled_trips"


def archive_url(day):
    b64 = base64.urlsafe_b64encode(FEED_URL.encode()).decode().rstrip("=")
    return ARCHIVE.format(day=day.isoformat(), b64=b64)


def fetch_day(con, day, root):
    if day >= datetime.now(timezone.utc).date():
        return "not over yet (archive days end at midnight UTC), skipped"
    trips_out = root / "trips" / f"date={day}.parquet"
    polls_out = root / "polls" / f"date={day}.parquet"
    if trips_out.exists() and polls_out.exists():
        return "skipped"
    url = archive_url(day)
    try:
        # The feed repeats each trip once per stop; keep one row per trip per poll.
        # Poll time comes from the file name (e.g. .../2026-12-10T00:00:13.588Z.pb):
        # files before mid-February have no fetch_timestamp column.
        # A GROUP BY (not a window) so DuckDB can spill to disk on big days.
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE polled AS
            SELECT timezone('UTC', coalesce(
                       try_strptime(regexp_extract(source_file, '([^/]+)\\.pb$', 1), '%Y-%m-%dT%H:%M:%S.%gZ'),
                       strptime(regexp_extract(source_file, '([^/]+)\\.pb$', 1), '%Y-%m-%dT%H:%M:%SZ')))
                   AS fetch_timestamp,
                   trip_id, start_date, route_id, schedule_relationship
            FROM (
                SELECT source_file, trip_id,
                       max(schedule_relationship) AS schedule_relationship,
                       any_value(start_date) AS start_date, any_value(route_id) AS route_id
                FROM read_parquet('{url}', hive_partitioning = false)
                WHERE trip_id IS NOT NULL
                GROUP BY source_file, trip_id
            )""")
    except duckdb.HTTPException as e:
        if "404" in str(e):
            return "not in archive"
        raise
    for d in ("trips", "polls"):
        (root / d).mkdir(parents=True, exist_ok=True)
    # Keep each trip_id's polls as segments: an unbroken stretch with the same
    # status and start_date. A change in either, or a gap of more than
    # SEGMENT_GAP_MINUTES, starts a new segment. aggregate.py works out which day's trip each segment is.
    con.execute(f"""
        COPY (
            WITH marked AS (
                SELECT *,
                       coalesce(date_diff('second', lag(fetch_timestamp) OVER w, fetch_timestamp)
                                    > {SEGMENT_GAP_MINUTES * 60}
                                OR lag(schedule_relationship) OVER w <> schedule_relationship
                                OR lag(start_date) OVER w IS DISTINCT FROM start_date,
                                true) AS new_segment
                FROM polled WINDOW w AS (PARTITION BY trip_id ORDER BY fetch_timestamp)
            ),
            numbered AS (
                SELECT *, sum(new_segment::INT) OVER (PARTITION BY trip_id ORDER BY fetch_timestamp)
                              AS segment
                FROM marked
            )
            SELECT trip_id, any_value(schedule_relationship) AS status,
                   min(fetch_timestamp) AS seg_start, max(fetch_timestamp) AS seg_end,
                   count(*) AS polls,
                   arg_max(route_id, fetch_timestamp) AS route_id_rt,
                   try_strptime(nullif(arg_max(start_date, fetch_timestamp), ''), '%Y%m%d')::DATE
                       AS start_date_rt
            FROM numbered GROUP BY trip_id, segment
        ) TO '{trips_out}.tmp' (FORMAT parquet)""")
    con.execute(f"""
        COPY (SELECT DISTINCT fetch_timestamp FROM polled ORDER BY 1)
        TO '{polls_out}.tmp' (FORMAT parquet)""")
    Path(f"{trips_out}.tmp").rename(trips_out)
    Path(f"{polls_out}.tmp").rename(polls_out)
    n, c = con.execute(f"""
        SELECT count(DISTINCT trip_id), count(DISTINCT trip_id) FILTER (WHERE status = {CANCELED})
        FROM '{trips_out}'""").fetchone()
    return f"{n:,} trip ids, {c:,} marked canceled at some point"


def main(start, end):
    root = data_dir()
    root.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET enable_progress_bar = false")
    con.execute(f"SET memory_limit = '{MEMORY_LIMIT}'")
    con.execute(f"SET threads = {THREADS}")
    # Spill to disk past the memory limit instead of failing.
    con.execute(f"SET temp_directory = '{root / 'duckdb_tmp'}'")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET TimeZone = 'America/New_York'")
    day = start
    while day <= end:
        print(day, fetch_day(con, day, root), flush=True)
        day += timedelta(days=1)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2]))
