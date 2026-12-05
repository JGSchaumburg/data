"""Route every populated 2020 census block to every destination school with r5py.

Reads <data-dir>/work (from prep.py) and <data-dir>/osm, <data-dir>/gtfs; writes one
travel-time matrix per mode under <data-dir>/work/tt/<mode>/. Destinations already routed
for a mode are skipped, so after a school point changes only the new point is routed.
Origins are routed in chunks and finished chunks are kept, so an interrupted run resumes.

  export JAVA_HOME=/path/to/jdk-21
  uv run --no-project --with r5py --with geopandas --with pyarrow python route.py \\
      --data-dir ../../../../student-pass-routing-data

Modes (Wednesday 2026-10-14, departure 7:00):
  walk48    walk only, 4.8 km/h (3 mph), capped at 75 minutes
  walk40    walk only, 4.0 km/h (2.5 mph), capped at 75 minutes
  walkdist  walk only, 1.2 km/h = 20 m per minute, capped at 180 minutes; minutes x 20 m
            is the walking-route distance
  transit   walk (4.8 km/h) plus any SEPTA bus, trolley, subway or Regional Rail, 60-minute
            departure window, median and 90th percentile over departures, capped at 90
  drive     car on OSM speeds, no traffic or parking, capped at 75 (off by default; no
            published figure uses it)

NaN in a matrix means over the mode's cap.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEPARTURE = dt.datetime(2026, 10, 14, 7, 0)  # GTFS local time, as r5py expects
WINDOW = dt.timedelta(minutes=60)
DEFAULT_MODES = ["walk48", "walk40", "walkdist", "transit"]
ALL_MODES = DEFAULT_MODES + ["drive"]


def parse_args():
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--data-dir", type=Path, required=True, help="folder prep.py wrote to")
    p.add_argument(
        "--modes",
        nargs="+",
        choices=ALL_MODES,
        default=DEFAULT_MODES,
        help="modes to route (default: walk48 walk40 walkdist transit)",
    )
    p.add_argument("--drive", action="store_true", help="also route the drive mode")
    p.add_argument("--threads", type=int, default=6, help="origins routed in parallel (default 6)")
    p.add_argument(
        "--chunk-size",
        type=int,
        default=1000,
        help="origins per saved chunk (default 1000)",
    )
    p.add_argument("--max-memory", default="4G", help="Java heap for R5 (default 4G)")
    p.add_argument(
        "--limit",
        type=int,
        default=0,
        help="route only the first N origins, into a separate test folder",
    )
    p.add_argument("--java-home", help="Java 21 home (default: $JAVA_HOME)")
    p.add_argument(
        "--r5-jar",
        type=Path,
        help="R5 jar to use; by default the one in ~/.cache/r5py is copied into "
        "the private cache (r5py downloads it if neither exists)",
    )
    return p.parse_args()


ARGS = parse_args()
DATA = ARGS.data_dir.resolve()
WORK = DATA / "work"
CACHE = DATA / "r5py_cache"  # private: another r5py job may clean ~/.cache/r5py
if ARGS.java_home:
    os.environ["JAVA_HOME"] = ARGS.java_home
if not os.environ.get("JAVA_HOME"):
    raise SystemExit("set JAVA_HOME (or --java-home) to a Java 21 install")
os.environ["PATH"] = f"{os.environ['JAVA_HOME']}/bin:{os.environ['PATH']}"
os.environ["LOCALAPPDATA"] = str(CACHE)
(CACHE / "r5py").mkdir(parents=True, exist_ok=True)
JAR_NAME = "r5-v7.5.1-r5py-all.jar"
jar = ARGS.r5_jar or Path.home() / ".cache" / "r5py" / JAR_NAME
if jar.exists() and not (CACHE / "r5py" / JAR_NAME).exists():
    shutil.copy2(jar, CACHE / "r5py" / JAR_NAME)

import geopandas as gpd  # noqa: E402
import pandas as pd  # noqa: E402
import pyarrow.fs  # noqa: E402

pyarrow.fs.LocalFileSystem()  # set up pyarrow's filesystem before the JVM starts
# read inputs before r5py starts the JVM (pyarrow cannot set up its filesystem after)
ORIGINS = gpd.read_parquet(WORK / "origins.parquet")[["id", "geometry"]]
DESTINATIONS = gpd.read_parquet(WORK / "destinations.parquet")[["id", "geometry"]]
sys.argv = [sys.argv[0], "--max-memory", ARGS.max_memory]  # r5py reads its options here
import r5py  # noqa: E402
from r5py import TransportMode as TM  # noqa: E402


def _compute_threaded(self):
    """r5py 1.1.7 routes origins one at a time; run the same per-origin call on threads.

    JPype releases the GIL inside Java calls, so R5 searches run in parallel on one shared
    network. The per-origin code is r5py's own (TravelTimeMatrix._travel_times_per_origin).
    """
    self._prepare_origins_destinations()
    self.request.destinations = self.destinations
    with ThreadPoolExecutor(ARGS.threads) as pool:
        parts = list(pool.map(self._travel_times_per_origin, self.origins.id))
    return pd.concat(parts, ignore_index=True)


r5py.TravelTimeMatrix._compute = _compute_threaded


def settings(mode: str) -> dict:
    base = {"departure": DEPARTURE, "max_time": dt.timedelta(minutes=75)}
    if mode == "walk48":
        return base | {"transport_modes": [TM.WALK], "speed_walking": 4.8}
    if mode == "walk40":
        return base | {"transport_modes": [TM.WALK], "speed_walking": 4.0}
    if mode == "walkdist":
        return base | {
            "transport_modes": [TM.WALK],
            "speed_walking": 1.2,
            "max_time": dt.timedelta(minutes=180),
        }
    if mode == "drive":
        return base | {"transport_modes": [TM.CAR]}
    if mode == "transit":
        return base | {
            "transport_modes": [TM.TRANSIT, TM.WALK],
            "speed_walking": 4.8,
            "max_time": dt.timedelta(minutes=90),
            "departure_time_window": WINDOW,
            "percentiles": [50, 90],
        }
    raise SystemExit(f"unknown mode {mode}")


def routed_ids(mode_dir: Path) -> set[str]:
    done = set()
    for meta in mode_dir.glob("*/batch.json"):
        m = json.loads(meta.read_text())
        if m.get("complete"):
            done |= set(m["destinations"])
    return done


def main() -> None:
    modes = list(dict.fromkeys(ARGS.modes + (["drive"] if ARGS.drive else [])))
    origins = ORIGINS
    dest_all = DESTINATIONS
    tt_root = WORK / ("tt" if not ARGS.limit else f"tt_test{ARGS.limit}")
    if ARGS.limit:
        origins = origins.head(ARGS.limit)
    t0 = time.time()
    net = r5py.TransportNetwork(
        DATA / "osm" / "philadelphia.osm.pbf",
        [str(DATA / "gtfs" / "google_bus.zip"), str(DATA / "gtfs" / "google_rail.zip")],
    )
    print(f"network ready in {time.time() - t0:.0f}s", flush=True)
    log = DATA / "logs" / "route_timing.csv"
    log.parent.mkdir(exist_ok=True)
    for mode in modes:
        mode_dir = tt_root / mode
        mode_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_all[~dest_all["id"].isin(routed_ids(mode_dir))].sort_values("id")
        if dest.empty:
            print(f"{mode}: every destination already routed", flush=True)
            continue
        key = hashlib.sha1("\n".join(dest["id"]).encode()).hexdigest()[:10]
        bdir = mode_dir / key
        bdir.mkdir(exist_ok=True)
        meta = {
            "mode": mode,
            "destinations": dest["id"].tolist(),
            "origins": len(origins),
            "settings": {k: str(v) for k, v in settings(mode).items()},
            "r5py": r5py.__version__,
            "complete": False,
        }
        (bdir / "batch.json").write_text(json.dumps(meta, indent=1))
        t1 = time.time()
        n_chunks = (len(origins) + ARGS.chunk_size - 1) // ARGS.chunk_size
        for k in range(n_chunks):
            part = bdir / f"part_{k:03d}.parquet"
            if part.exists():
                continue
            o = origins.iloc[k * ARGS.chunk_size : (k + 1) * ARGS.chunk_size]
            m = pd.DataFrame(
                r5py.TravelTimeMatrix(net, origins=o, destinations=dest, **settings(mode))
            )
            m = m.rename(columns={"travel_time_p50": "travel_time"})
            with open(part.with_suffix(".tmp"), "wb") as fh:  # file handle: no pyarrow filesystem
                m.to_parquet(fh)
            part.with_suffix(".tmp").rename(part)
            print(
                f"{mode} batch {key}: chunk {k + 1}/{n_chunks} ({time.time() - t1:.0f}s)",
                flush=True,
            )
        meta["complete"] = True
        meta["seconds"] = round(time.time() - t1)
        (bdir / "batch.json").write_text(json.dumps(meta, indent=1))
        new = not log.exists()
        with open(log, "a") as f:
            if new:
                f.write("finished,mode,batch,origins,destinations,threads,seconds\n")
            f.write(
                f"{dt.datetime.now().isoformat(timespec='seconds')},{mode},{key},"
                f"{len(origins)},{len(dest)},{ARGS.threads},{meta['seconds']}\n"
            )
        print(
            f"{mode}: {len(origins)} origins x {len(dest)} destinations in {meta['seconds']}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
