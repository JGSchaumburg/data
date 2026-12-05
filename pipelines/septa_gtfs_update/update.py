"""Move the SEPTA GTFS-based datasets to the newest schedule release.

Source:   https://github.com/septadev/GTFS/releases (one release per schedule version; the tag gives
          the date it takes effect plus a reissue digit, e.g. v202611220 is the first issue of the
          schedule starting 2026-11-22).
Changes:  GTFS_TAG in ../septa_accelerate_stations/build.py, which septa_bus_routes/build.py,
          build_plan_projects.py and build_frequent_coverage.py all read; the three measured days
          (DAYS) in ../septa_bus_routes/build.py; and the release, start date and measured days
          quoted in those scripts' docstrings and the READMEs that describe them.
Run:      python update.py latest                 print the newest release tag
          python update.py pinned                 print the release the scripts use now
          python update.py apply TAG [CACHE_DIR]  rewrite the files above for TAG
Then rerun the builds (see README.md). Standard library only.

The measured days are a Wednesday, Saturday and Sunday in the first Monday-to-Sunday week on or
after the release's start date in which neither the bus nor the rail feed removes service on any
day (no calendar_dates.txt row with exception_type 2). That skips holiday weeks. Applied to
v202611010 it gives Wednesday 2026-11-18, Saturday 2026-11-21 and Sunday 2026-11-22, the days that
were picked by hand.

`apply` stops with an error if any text it expects to replace is missing, so a reworded docstring
or README is noticed instead of silently left on the old release.
"""
import csv
import io
import json
import os
import re
import sys
import tempfile
import urllib.request
import zipfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACCELERATE = ROOT / "pipelines/septa_accelerate_stations"
BUS = ROOT / "pipelines/septa_bus_routes"
BUS_DATA = ROOT / "datasets/septa-region/septa-bus-routes/README.md"
ACCELERATE_DATA = ROOT / "datasets/septa-region/septa-accelerate-station-service/README.md"

RELEASES = "https://api.github.com/repos/septadev/GTFS/releases?per_page=100"
ZIP_URL = "https://github.com/septadev/GTFS/releases/download/{tag}/gtfs_public.zip"
TAG = re.compile(r"^v(\d{8})(\d)$")


def get(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "tfp-data-gtfs-update"}
    if os.environ.get("GITHUB_TOKEN"):  # only to raise the API rate limit; the releases are public
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        return json.load(r)


def latest():
    """Newest published release with a gtfs_public.zip. Tags compare as strings: same length, date first."""
    tags = [r["tag_name"] for r in get(RELEASES)
            if not r["draft"] and not r["prerelease"] and TAG.match(r["tag_name"])
            and any(a["name"] == "gtfs_public.zip" for a in r["assets"])]
    if not tags:
        raise SystemExit("no SEPTA GTFS releases found")
    return max(tags)


def pinned():
    m = re.search(r'^GTFS_TAG = "(v\d{9})"$', (ACCELERATE / "build.py").read_text(), re.M)
    return m.group(1)


def start_of(tag):
    d = TAG.match(tag).group(1)
    return date(int(d[:4]), int(d[4:6]), int(d[6:]))


def feed_calendars(zip_path):
    """(set of dates with a service removal, last date any calendar covers) across bus and rail."""
    removed, ends = set(), []
    outer = zipfile.ZipFile(zip_path)
    for kind in ("bus", "rail"):
        inner = zipfile.ZipFile(io.BytesIO(outer.read(f"google_{kind}.zip")))
        read = lambda f: list(csv.DictReader(io.TextIOWrapper(inner.open(f), encoding="utf-8-sig")))  # noqa: E731
        ends += [r["end_date"] for r in read("calendar.txt")]
        removed |= {r["date"] for r in read("calendar_dates.txt") if r["exception_type"] == "2"}
    return removed, max(ends)


def measured_days(tag, zip_path):
    removed, last = feed_calendars(zip_path)
    start = start_of(tag)
    monday = start + timedelta(days=(7 - start.weekday()) % 7)
    while (monday + timedelta(days=6)).strftime("%Y%m%d") <= last:
        week = [monday + timedelta(days=i) for i in range(7)]
        if not any(d.strftime("%Y%m%d") in removed for d in week):
            return week[2], week[5], week[6]
        monday += timedelta(days=7)
    raise SystemExit(f"{tag}: no week without service removals before the calendars end ({last})")


def replace(path, old, new, count=1):
    """Replace old with new exactly `count` times in path, or stop."""
    text = path.read_text()
    found = text.count(old)
    if found != count:
        raise SystemExit(f"{path.relative_to(ROOT)}: expected {count} of {old!r}, found {found}")
    path.write_text(text.replace(old, new))


def sub(path, pattern, new):
    """Replace the single regex match in path, or stop."""
    text = path.read_text()
    out, n = re.subn(pattern, new, text, flags=re.M)
    if n != 1:
        raise SystemExit(f"{path.relative_to(ROOT)}: expected 1 match of {pattern!r}, found {n}")
    path.write_text(out)


def apply(tag, cache_dir=None):
    old = pinned()
    if tag <= old:
        raise SystemExit(f"{tag} is not newer than the pinned {old}")
    cache = Path(cache_dir or tempfile.mkdtemp())
    cache.mkdir(parents=True, exist_ok=True)
    zip_path = cache / f"septa_gtfs_{tag}.zip"  # the name build.py looks for, so the builds reuse it
    if not zip_path.exists():
        urllib.request.urlretrieve(ZIP_URL.format(tag=tag), zip_path)
    wed, sat, sun = measured_days(tag, zip_path)
    old_start, new_start = start_of(old).isoformat(), start_of(tag).isoformat()
    long = lambda d: f"{d:%A} {d.isoformat()}"  # noqa: E731
    new_days = f"{long(wed)}, {long(sat)} and {long(sun)}"
    today = date.today().isoformat()

    # The pinned release. Every script that uses GTFS reads this one constant.
    replace(ACCELERATE / "build.py", f'GTFS_TAG = "{old}"', f'GTFS_TAG = "{tag}"')

    # The measured days, in code and in prose.
    bus = BUS / "build.py"
    text = bus.read_text()
    m = re.search(r"between 7:00 and 19:00 on (Wednesday \S+, Saturday \S+ and Sunday \S+)\.", text)
    if not m:
        raise SystemExit("septa_bus_routes/build.py: measured days not found in the docstring")
    old_days = m.group(1)
    sub(bus, r'^DAYS = \{.*\}$',
        f'DAYS = {{"wed": ("{wed:%Y%m%d}", "wednesday"), "sat": ("{sat:%Y%m%d}", "saturday"), "sun": ("{sun:%Y%m%d}", "sunday")}}')
    replace(bus, old_days, new_days)
    replace(bus, f"schedule starting {old_start}", f"schedule starting {new_start}")
    replace(BUS_DATA, f"in force from {old_start}, measured on {old_days}.",
            f"in force from {new_start}, measured on {new_days}.")
    sub(BUS_DATA, r"^- \*\*Pulled on:\*\* \S+ \(GTFS\)", f"- **Pulled on:** {today} (GTFS)")

    # The release named as a source. Notes that record what was checked by hand against a release
    # (the ACC-011 and ACC-028 notes in build_plan_projects.py) keep the release they were checked
    # against; the pull request asks the reviewer to recheck them.
    replace(bus, f"release {old} (https://github.com/septadev/GTFS/releases/tag/{old},",
            f"release {tag} (https://github.com/septadev/GTFS/releases/tag/{tag},")
    replace(ACCELERATE / "build.py", f"release {old} (https://github.com/septadev/GTFS/releases/tag/{old}):",
            f"release {tag} (https://github.com/septadev/GTFS/releases/tag/{tag}):")
    replace(ACCELERATE / "build_plan_projects.py", f"SEPTA GTFS release {old}:", f"SEPTA GTFS release {tag}:")
    replace(ACCELERATE / "build_frequent_coverage.py", f"SEPTA GTFS release {old} (", f"SEPTA GTFS release {tag} (")
    for readme in (ACCELERATE / "README.md", BUS / "README.md"):
        replace(readme, f"Downloads SEPTA GTFS release `{old}`", f"Downloads SEPTA GTFS release `{tag}`")
    link = lambda t, s: f"SEPTA GTFS release [`{t}`](https://github.com/septadev/GTFS/releases/tag/{t}) (schedule starting {s})"  # noqa: E731
    replace(BUS_DATA, link(old, old_start), link(tag, new_start))
    replace(BUS_DATA, f"These numbers are for `{old}`.", f"These numbers are for `{tag}`.")
    sub(ACCELERATE_DATA, re.escape(link(old, old_start)) + r"\. Pulled \S+\.", f"{link(tag, new_start)}. Pulled {today}.")

    summary = dict(old_tag=old, new_tag=tag, old_start=old_start, new_start=new_start,
                   old_days=old_days, new_days=new_days)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    if sys.argv[1:2] == ["latest"] and len(sys.argv) == 2:
        print(latest())
    elif sys.argv[1:2] == ["pinned"] and len(sys.argv) == 2:
        print(pinned())
    elif sys.argv[1:2] == ["apply"] and len(sys.argv) in (3, 4):
        apply(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    else:
        sys.exit(__doc__)
