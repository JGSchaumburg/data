"""SEPTA scheduled service by route for every schedule version since a start date.

Usage:
    python build.py ZIP_DIR [--since 2015-07-20] [--out OUTPUT_DIR] [--workers N] [--all]

Source:   SEPTA GTFS releases (https://github.com/septadev/GTFS/releases). Which releases exist, and the
          size and SHA-256 of each zip, come from datasets/septa-region/septa-gtfs-releases/. For each
          schedule start date the last reissue is used. The zips are read from ZIP_DIR, named
          septa_gtfs_<tag>.zip (the name septa_accelerate_stations/build.py uses); a missing one is
          downloaded there. They are about 20 MB each and are not committed.
Produces: OUTPUT_DIR (default datasets/septa-region/septa-schedule-history/):
          septa-schedule-route-history.csv    one row per schedule version per route with trips
          septa-schedule-network-history.csv  one row per schedule version: network-wide counts
Standard library only. Rerunning is incremental: versions already in the route file are kept, except
the newest one, whose measured days can move when a newer version starts. After changing this script, run
with --all to rebuild every version.

Measured days. Each version is measured on one Wednesday, Saturday and Sunday while it was the schedule
in force, from its start date to the day before the next version starts (the newest version: to the end
of its calendars). Preferred: the days in the first Monday-to-Sunday week in that window in which neither
the bus nor the rail feed removes service on any day (no calendar_dates.txt row with exception_type 2),
the rule pipelines/septa_gtfs_update/update.py uses, so the newest version matches the SEPTA bus routes
dataset. If no such week fits, each day is the first of its weekday in the window with no removal that
day (`measured_rule` = clean_day). If a weekday has no such day, it is the first of that weekday in the window
(`measured_rule` = first_day): some short reissues remove a little service on every day. If the window holds
no such weekday at all (versions in force for under a week), that day is blank.

A feed (bus or rail) whose calendars do not cover a measured day leaves its routes blank for that day,
rather than zero: a few zips carry a rail feed that starts after the version's own start date.

School routes (route numbers 400 to 499, run on school days only) are flagged in `school_route` and left out
of the network bus counts, which otherwise swing by about 26 routes between summer and the school year.

Frequency is measured as in pipelines/septa_bus_routes/build.py: for each route and direction, the trips
whose first departure is between 7:00 and 19:00; average headway = 720 minutes / trips; maximum gap =
longest wait in that window, counting from 7:00 to the first trip and from the last trip to 19:00; the
less frequent direction is reported; only directions with at least two trips count. Daily trips, first
and last departure count every trip of the day, both directions.
"""
import argparse
import csv
import io
import os
import sys
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "datasets/septa-region/septa-gtfs-releases/septa-gtfs-releases.csv"
OUT = ROOT / "datasets/septa-region/septa-schedule-history"
URL = "https://github.com/septadev/GTFS/releases/download/{tag}/{asset}"
WINDOW = (7 * 3600, 19 * 3600)
DAYS = {"wed": 2, "sat": 5, "sun": 6}  # Python weekday numbers
MODES = {"0": "trolley", "1": "metro", "2": "regional rail", "3": "bus", "11": "trackless trolley"}
FREQUENT_RED = "EF3340"  # SEPTA's "Frequent Red" route color, used since the 2026 bus network redesign

ROUTE_COLS = ["tag", "schedule_start", "feed", "mode", "route_id", "route", "name", "route_color", "septa_frequent_red",
              "school_route"]
for _k in DAYS:
    ROUTE_COLS += [f"{_k}_date", f"{_k}_trips_7_19", f"{_k}_avg_headway_min", f"{_k}_max_gap_min",
                   f"{_k}_trips_day", f"{_k}_first", f"{_k}_last"]
NET_COLS = ["tag", "schedule_start", "next_schedule_start", "days_in_force", "measured_rule", "wed_date", "sat_date",
            "sun_date", "bus_routes_wed", "school_routes_wed", "bus_trips_wed", "bus_trips_sat", "bus_trips_sun",
            "bus_routes_15min_wed", "bus_routes_15min_all_days", "bus_routes_frequent_red",
            "bus_routes_frequent_red_15min_wed", "metro_trolley_trips_wed", "regional_rail_trips_wed"]
BUS_MODES = ("bus", "trackless trolley")


def ymd(s):
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def seconds(hms):
    h, m, s = map(int, hms.split(":"))
    return h * 3600 + m * 60 + s


def hhmm(sec):
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}"  # GTFS style: after midnight is 24:xx, 25:xx


def versions(since):
    """[(tag, asset, bytes, start, next_start)] for the last reissue of each schedule start on or after since."""
    last = {}
    with open(MANIFEST, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):  # sorted by start, then publication
            if r["asset"]:
                last[r["schedule_start"]] = r
    starts = sorted(last)
    out = []
    for i, s in enumerate(starts):
        if s >= since:
            r = last[s]
            out.append((r["tag"], r["asset"], int(r["asset_bytes"]), s, starts[i + 1] if i + 1 < len(starts) else ""))
    return out


def zip_path(zip_dir, tag, asset, size):
    p = Path(zip_dir) / f"septa_gtfs_{tag}.zip"
    if not p.exists() or p.stat().st_size != size:
        tmp = p.with_suffix(".part")
        urllib.request.urlretrieve(URL.format(tag=tag, asset=asset), tmp)
        if tmp.stat().st_size != size:
            raise SystemExit(f"{tag}: downloaded {tmp.stat().st_size} bytes, the release list says {size}")
        tmp.rename(p)
    return p


def read_feed(outer, kind):
    """A function returning the rows of one file of the bus or rail feed.

    Older feeds pad headers and values with spaces (the rail feed's calendar files, 2016-2025; some bus
    files in 2020), so both are stripped. A missing calendar_dates.txt (three versions) reads as no rows;
    any other missing file stops the build."""
    inner = zipfile.ZipFile(io.BytesIO(outer.read(f"google_{kind}.zip")))
    names = set(inner.namelist())

    def rows(f):
        if f"{f}.txt" not in names:
            if f == "calendar_dates":
                return
            raise SystemExit(f"{outer.filename}: google_{kind}.zip has no {f}.txt")
        reader = csv.reader(io.TextIOWrapper(inner.open(f"{f}.txt"), encoding="utf-8-sig"))
        header = [h.strip() for h in next(reader, [])]
        for r in reader:
            if r:
                yield {h: v.strip() for h, v in zip(header, r)}
    return rows


def pick_days(start, end, removed):
    """{'wed': date|None, ...} and the rule used. end is exclusive."""
    monday = start + timedelta(days=(7 - start.weekday()) % 7)
    while monday + timedelta(days=6) < end:
        week = [monday + timedelta(days=i) for i in range(7)]
        if not any(d in removed for d in week):
            return {k: week[w] for k, w in DAYS.items()}, "clean_week"
        monday += timedelta(days=7)
    days, rule = {}, "clean_day"
    for k, w in DAYS.items():
        first = start + timedelta(days=(w - start.weekday()) % 7)
        d = first
        while d < end and d in removed:
            d += timedelta(days=7)
        if d >= end and first < end:
            d, rule = first, "first_day"
        days[k] = d if d < end else None
    return days, rule


def covers(cal, cdates, d):
    """Whether any calendar of the feed is in force on d (or a calendar_dates row adds service that day)."""
    ds = d.strftime("%Y%m%d")
    return any(c["start_date"] <= ds <= c["end_date"] for c in cal) or \
        any(x["date"] == ds and x["exception_type"] == "1" for x in cdates)


def is_school(route):
    return route.isdigit() and 400 <= int(route) <= 499


def active_services(cal, cdates, d):
    dow = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[d.weekday()]
    ds = d.strftime("%Y%m%d")
    s = {c["service_id"] for c in cal if c[dow] == "1" and c["start_date"] <= ds <= c["end_date"]}
    for x in cdates:
        if x["date"] == ds:
            (s.add if x["exception_type"] == "1" else s.discard)(x["service_id"])
    return s


def measure(args):
    """All rows for one schedule version."""
    tag, path, start_s, next_s = args
    outer = zipfile.ZipFile(path)
    feeds = {k: read_feed(outer, k) for k in ("bus", "rail")}
    cals = {k: (list(f("calendar")), list(f("calendar_dates"))) for k, f in feeds.items()}
    removed = {ymd(x["date"]) for cal, cd in cals.values() for x in cd if x["exception_type"] == "2"}
    start = date.fromisoformat(start_s)
    cal_end = max(ymd(c["end_date"]) for cal, _ in cals.values() for c in cal) + timedelta(days=1)
    end = min(date.fromisoformat(next_s), cal_end) if next_s else cal_end
    days, rule = pick_days(start, end, removed)

    rows = []
    for kind, read in feeds.items():
        cal, cdates = cals[kind]
        active = {k: active_services(cal, cdates, d) if d else set() for k, d in days.items()}
        covered = {k: bool(d) and covers(cal, cdates, d) for k, d in days.items()}
        routes = {r["route_id"]: r for r in read("routes")}
        trips = {t["trip_id"]: t for t in read("trips")}
        first = {}
        for st in read("stop_times"):
            tid, seq = st["trip_id"], int(st["stop_sequence"])
            if tid not in trips or not st["departure_time"]:
                continue
            if tid not in first or seq < first[tid][0]:
                first[tid] = (seq, seconds(st["departure_time"]))
        starts = defaultdict(list)
        for tid, (_, dep) in first.items():
            t = trips[tid]
            for k in DAYS:
                if t["service_id"] in active[k]:
                    starts[(t["route_id"], k)].append((t.get("direction_id", "0") or "0", dep))
        for rid, r in routes.items():
            if not any(starts.get((rid, k)) for k in DAYS):
                continue  # no trips on any measured day
            color = (r.get("route_color") or "").upper()
            row = dict(tag=tag, schedule_start=start_s, feed=kind, mode=MODES.get(r["route_type"], r["route_type"]),
                       route_id=rid, route=r["route_short_name"] or rid, name=r["route_long_name"], route_color=color,
                       septa_frequent_red=str(color == FREQUENT_RED).lower(),
                       school_route=str(r["route_type"] == "3" and is_school(r["route_short_name"])).lower())
            for k in DAYS:
                xs = starts.get((rid, k), [])
                row[f"{k}_date"] = days[k].isoformat() if days[k] else ""
                avg = gap = None
                n_window = None
                for d in ("0", "1"):
                    w = sorted(dep for dd, dep in xs if dd == d and WINDOW[0] <= dep < WINDOW[1])
                    if len(w) < 2:
                        continue
                    gaps = [w[0] - WINDOW[0]] + [b - a for a, b in zip(w, w[1:])] + [WINDOW[1] - w[-1]]
                    a, g = 720 / len(w), max(gaps) / 60
                    if avg is None or a > avg:
                        n_window = len(w)
                    avg, gap = (a, g) if avg is None else (max(avg, a), max(gap, g))
                deps = [dep for _, dep in xs]
                if not covered[k]:  # this feed has no calendar in force that day: unknown, not zero
                    for c in ("trips_7_19", "avg_headway_min", "max_gap_min", "trips_day", "first", "last"):
                        row[f"{k}_{c}"] = ""
                    continue
                row[f"{k}_trips_7_19"] = n_window if n_window is not None else ""
                row[f"{k}_avg_headway_min"] = f"{avg:.1f}" if avg is not None else ""
                row[f"{k}_max_gap_min"] = f"{gap:.1f}" if gap is not None else ""
                row[f"{k}_trips_day"] = len(deps) if deps else ""
                row[f"{k}_first"] = hhmm(min(deps)) if deps else ""
                row[f"{k}_last"] = hhmm(max(deps)) if deps else ""
            rows.append(row)
    rows.sort(key=lambda r: (r["feed"], not r["route"].isdigit(), int(r["route"]) if r["route"].isdigit() else 0, r["route"], r["route_id"]))
    covered_any = {(kind, k): bool(days[k]) and covers(*cals[kind], days[k]) for kind in cals for k in DAYS}
    net = network(tag, start_s, next_s, (end - start).days, rule, days, covered_any, rows)
    return tag, rows, net


def network(tag, start_s, next_s, n_days, rule, days, covered, rows):
    """One row of network-wide counts. A count is blank, not zero, when its day was not measured or its feed
    does not cover that day."""
    bus = [r for r in rows if r["mode"] in BUS_MODES and r["school_route"] != "true"]
    num = lambda r, c: float(r[c]) if r[c] != "" else None
    fast = lambda r, k: (num(r, f"{k}_avg_headway_min") or 999) <= 15
    red = [r for r in bus if r["septa_frequent_red"] == "true"]
    ok = lambda feed, *ks: all(covered[(feed, k)] for k in ks)

    def val(feed, ks, f):
        return f() if ok(feed, *ks) else ""

    def total(rs, k):
        return sum(int(r[f"{k}_trips_day"] or 0) for r in rs)
    rail_modes = lambda ms: [r for r in rows if r["mode"] in ms]
    return dict(tag=tag, schedule_start=start_s, next_schedule_start=next_s, days_in_force=n_days, measured_rule=rule,
                wed_date=days["wed"].isoformat() if days["wed"] else "",
                sat_date=days["sat"].isoformat() if days["sat"] else "",
                sun_date=days["sun"].isoformat() if days["sun"] else "",
                bus_routes_wed=val("bus", ["wed"], lambda: sum(1 for r in bus if r["wed_trips_day"] != "")),
                school_routes_wed=val("bus", ["wed"], lambda: sum(1 for r in rows if r["school_route"] == "true"
                                                                 and r["wed_trips_day"] != "")),
                bus_trips_wed=val("bus", ["wed"], lambda: total(bus, "wed")),
                bus_trips_sat=val("bus", ["sat"], lambda: total(bus, "sat")),
                bus_trips_sun=val("bus", ["sun"], lambda: total(bus, "sun")),
                bus_routes_15min_wed=val("bus", ["wed"], lambda: sum(fast(r, "wed") for r in bus)),
                bus_routes_15min_all_days=val("bus", list(DAYS), lambda: sum(all(fast(r, k) for k in DAYS) for r in bus)),
                # Blank, not zero, before SEPTA used the color (the 2026 redesign).
                bus_routes_frequent_red=len(red) if red else "",
                bus_routes_frequent_red_15min_wed=val("bus", ["wed"], lambda: sum(fast(r, "wed") for r in red)) if red else "",
                metro_trolley_trips_wed=val("bus", ["wed"], lambda: total(rail_modes(("metro", "trolley")), "wed")),
                regional_rail_trips_wed=val("rail", ["wed"], lambda: total(rail_modes(("regional rail",)), "wed")))


def load(path):
    if not path.exists():
        return []
    return list(csv.DictReader(open(path, encoding="utf-8")))


def write(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("zip_dir")
    ap.add_argument("--since", default="2015-07-20")  # SEPTA's first release on GitHub
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--all", action="store_true", help="rebuild every version, not only new ones")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    route_path, net_path = out / "septa-schedule-route-history.csv", out / "septa-schedule-network-history.csv"

    vs = versions(a.since)
    old_routes, old_net = ([], []) if a.all else (load(route_path), load(net_path))
    have = {r["tag"] for r in old_net}
    # Redo versions not yet built, and the newest one already built: its window ends when a newer one starts.
    built_in_order = [v for v in vs if v[0] in have]
    redo = {v[0] for v in vs if v[0] not in have} | ({built_in_order[-1][0]} if built_in_order else set())
    wanted = {v[0] for v in vs}
    todo = [v for v in vs if v[0] in redo]
    print(f"{len(vs)} schedule versions since {a.since}; building {len(todo)}", file=sys.stderr)

    jobs = [(tag, str(zip_path(a.zip_dir, tag, asset, size)), s, n) for tag, asset, size, s, n in todo]
    new_rows, new_net = {}, {}
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for i, (tag, rows, net) in enumerate(pool.map(measure, jobs), 1):
            new_rows[tag], new_net[tag] = rows, net
            print(f"  {i}/{len(jobs)} {tag}: {len(rows)} routes, rule {net['measured_rule']}", file=sys.stderr)

    keep = lambda r: r["tag"] in wanted and r["tag"] not in redo
    by_tag = defaultdict(list)
    for r in old_routes:
        if keep(r):
            by_tag[r["tag"]].append(r)
    by_tag.update(new_rows)
    nets = {r["tag"]: r for r in old_net if keep(r)} | new_net
    order = [v[0] for v in vs]
    write(route_path, [r for t in order for r in by_tag.get(t, [])], ROUTE_COLS)
    write(net_path, [nets[t] for t in order if t in nets], NET_COLS)
    print(f"wrote {sum(len(by_tag.get(t, [])) for t in order)} route rows and {len(nets)} versions to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
