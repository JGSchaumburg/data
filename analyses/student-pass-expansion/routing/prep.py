"""Download and prepare everything the school-trip routing needs.

Two steps, run together by default:

  network  Download Geofabrik's Pennsylvania OSM extract, check its .md5, clip it to the
           Philadelphia bounding box with osmium, and copy the SEPTA GTFS snapshot into a
           fresh folder, unpacking its google_bus.zip and google_rail.zip.
  inputs   Read the Philly School Data Explorer tables (read-only) and write the routing
           inputs: populated 2020 census block points (origins), block-to-catchment
           assignments, school points and grade shares, the 2025-26 catchment flows, and
           the destination list.

Everything is written under --data-dir, which should be outside any git repository.

  uv run --no-project --with r5py --with geopandas --with pyarrow python prep.py \\
      --data-dir ../../../../student-pass-routing-data \\
      --school-repo /path/to/philly-school-data-explorer \\
      --gtfs-zip /path/to/v202608233.zip

Destination ids are "<school_id>@<lat>,<lon>", so a school whose point moves gets a new
destination and route.py routes only the new points. --location-overrides takes a CSV
(school_id, lat, lon) to test other school points without touching the school data.
"""

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PBF_URL = "https://download.geofabrik.de/north-america/us/pennsylvania-latest.osm.pbf"
BBOX = "-75.40,39.83,-74.90,40.18"
SY = 2026  # school year 2025-26 (spring year)
BOUNDARY_SY = 2025  # 2024-25 catchment map, the latest published
CRS_FT = "EPSG:2272"  # PA South, US feet
ES_GRADES = {"K", "01", "02", "03", "04"}
MS_GRADES = {"07", "08"}
HS_GRADES = {"09", "10", "11", "12"}
BANDS = {"g712": ["07", "08", "09", "10", "11", "12"], "g56": ["05", "06"]}
SERVED = ["middle", "k_8", "6_12", "high", "k_12", "elementary"]


def parse_args():
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="working folder for downloads, matrices and logs (outside any repo)",
    )
    p.add_argument(
        "--school-repo",
        type=Path,
        help="Philly School Data Explorer checkout (needed for the inputs step)",
    )
    p.add_argument(
        "--gtfs-zip",
        type=Path,
        help="SEPTA GTFS snapshot zip holding google_bus.zip and google_rail.zip "
        "(needed for the network step)",
    )
    p.add_argument(
        "--steps",
        nargs="+",
        choices=["network", "inputs"],
        default=["network", "inputs"],
        help="steps to run (default: both)",
    )
    p.add_argument("--pbf-url", default=PBF_URL, help="OSM extract to download")
    p.add_argument("--bbox", default=BBOX, help="clip box, west,south,east,north")
    p.add_argument(
        "--refresh-osm",
        action="store_true",
        help="download the OSM extract again even if one is already in --data-dir",
    )
    p.add_argument(
        "--location-overrides",
        type=Path,
        help="CSV of school_id,lat,lon replacing those schools' points",
    )
    p.add_argument(
        "--sy",
        type=int,
        default=SY,
        help="school year (spring year) of flows, "
        "enrollment and school points (default 2026 = 2025-26)",
    )
    p.add_argument(
        "--boundary-sy",
        type=int,
        default=BOUNDARY_SY,
        help="catchment boundary year (default 2025 = the 2024-25 map)",
    )
    return p.parse_args()


def md5(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 (Geofabrik publishes md5)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    print(f"downloading {url}", flush=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "student-pass-routing/1.0"})
    with urllib.request.urlopen(req) as r, open(tmp, "wb") as f:  # noqa: S310 (fixed https URL)
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.rename(dest)


def step_network(args, manifest: dict) -> None:
    osm = args.data_dir / "osm"
    osm.mkdir(parents=True, exist_ok=True)
    full = osm / Path(args.pbf_url).name
    md5_file = osm / (full.name + ".md5")
    clip = osm / "philadelphia.osm.pbf"
    if args.refresh_osm or not full.exists():
        download(args.pbf_url + ".md5", md5_file)
        download(args.pbf_url, full)
    expected = md5_file.read_text().split()[0]
    got = md5(full)
    if got != expected:
        raise SystemExit(f"md5 mismatch for {full}: got {got}, expected {expected}")
    print(f"{full.name}: md5 ok ({got})")
    if args.refresh_osm or not clip.exists() or clip.stat().st_mtime < full.stat().st_mtime:
        if not shutil.which("osmium"):
            raise SystemExit(
                "osmium not found; install osmium-tool (e.g. brew install osmium-tool)"
            )
        subprocess.run(
            [
                "osmium",
                "extract",
                "-b",
                args.bbox,
                str(full),
                "-o",
                str(clip),
                "--overwrite",
            ],
            check=True,
        )
    head = subprocess.run(
        [
            "osmium",
            "fileinfo",
            "-g",
            "header.option.osmosis_replication_timestamp",
            str(full),
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    manifest["osm"] = {
        "url": args.pbf_url,
        "md5": got,
        "replication_timestamp": head,
        "downloaded": dt.datetime.fromtimestamp(full.stat().st_mtime).isoformat(),
        "bbox": args.bbox,
        "clip": str(clip.name),
        "clip_bytes": clip.stat().st_size,
    }

    if not args.gtfs_zip:
        raise SystemExit("--gtfs-zip is required for the network step")
    gtfs = args.data_dir / "gtfs"
    if gtfs.exists():
        shutil.rmtree(gtfs)
    gtfs.mkdir(parents=True)
    snap = gtfs / "snapshot" / args.gtfs_zip.name
    snap.parent.mkdir()
    shutil.copy2(args.gtfs_zip, snap)
    feeds = {}
    with zipfile.ZipFile(snap) as z:
        names = {Path(n).name: n for n in z.namelist()}
        for want in ["google_bus.zip", "google_rail.zip"]:
            if want not in names:
                raise SystemExit(f"{want} not found in {args.gtfs_zip}")
            (gtfs / want).write_bytes(z.read(names[want]))
    for want in ["google_bus.zip", "google_rail.zip"]:
        with zipfile.ZipFile(gtfs / want) as z:
            info = z.read("feed_info.txt").decode() if "feed_info.txt" in z.namelist() else ""
            cal = (
                z.read("calendar.txt").decode().splitlines()
                if "calendar.txt" in z.namelist()
                else []
            )
        ends = sorted({row.split(",")[-1] for row in cal[1:] if row})
        feeds[want] = {"feed_info": info.strip(), "calendar_end_dates": ends[-3:]}
    manifest["gtfs"] = {
        "snapshot": args.gtfs_zip.name,
        "md5": md5(snap),
        "feeds": feeds,
    }
    print("gtfs:", json.dumps(feeds, indent=1))


def school_levels(enroll, sy: int):
    """Grades served (count > 0), school level, and grade-band shares of Oct 1 enrollment."""
    import pandas as pd

    e = enroll[(enroll["sy"] == sy) & (enroll["student_group"] == "all")]
    served = e[e["count"] > 0].groupby("school_id")["grade"].apply(set)
    out = pd.DataFrame({"grades": served})
    es = out["grades"].apply(lambda g: bool(g & ES_GRADES))
    ms = out["grades"].apply(lambda g: bool(g & MS_GRADES))
    hs = out["grades"].apply(lambda g: bool(g & HS_GRADES))
    out["school_level"] = "elementary"
    out.loc[hs, "school_level"] = "high"
    out.loc[ms & ~hs, "school_level"] = "middle"
    out.loc[ms & ~hs & es, "school_level"] = "k_8"
    out.loc[ms & hs, "school_level"] = "6_12"
    out.loc[ms & hs & es, "school_level"] = "k_12"
    out["enroll_all"] = e[e["grade"] == "ALL"].set_index("school_id")["count"]
    for band, grades in BANDS.items():
        n = e[e["grade"].isin(grades)].groupby("school_id")["count"].sum()
        out[f"enroll_{band}"] = n.reindex(out.index).fillna(0)
        out[f"{band}_share"] = out[f"enroll_{band}"] / out["enroll_all"]
    return out.drop(columns="grades").reset_index()


def schools_table(attr, sy: int):
    """School points: the school year's list, else the latest earlier list, else a later one."""
    import pandas as pd

    a = attr.sort_values("sy")
    located = a.dropna(subset=["lat", "lon"])
    earlier = located[located["sy"] <= sy].drop_duplicates("school_id", keep="last")
    later = located[located["sy"] > sy].drop_duplicates("school_id", keep="first")
    later = later[~later["school_id"].isin(earlier["school_id"])]
    pts = pd.concat([earlier, later]).set_index("school_id")
    cur = a[a["sy"] == sy].set_index("school_id")
    s = pts[["name", "governance", "lat", "lon", "sy"]].rename(columns={"sy": "location_sy"})
    for col in ["location_status", "correction_id"]:
        s[col] = pts[col] if col in pts else None
    s["in_sy_list"] = s.index.isin(cur.index)
    common = cur.index.intersection(s.index)
    for col in ["name", "governance", "level", "admission_type"]:
        s.loc[common, col] = cur.loc[common, col]
    return s.reset_index()


def step_inputs(args, manifest: dict) -> None:
    import geopandas as gpd
    import pandas as pd

    if not args.school_repo:
        raise SystemExit("--school-repo is required for the inputs step")
    core = args.school_repo / "core"
    sys.path.insert(0, str(args.school_repo / "src"))
    from phillyschools.geography import (
        blocks,
    )  # the school data repo's own reader (read-only)

    work = args.data_dir / "work"
    work.mkdir(parents=True, exist_ok=True)

    b = blocks()  # 2020 TIGER blocks with P1_001N total population, EPSG:2272
    print("blocks", len(b), "population", int(b["pop20"].sum()))
    b["geometry"] = b.geometry.representative_point()  # interior point
    b = b[b["pop20"] > 0].copy()
    print("populated blocks", len(b), "population", int(b["pop20"].sum()))

    c = gpd.read_parquet(core / "catchment.parquet")
    c = c[c["sy"] == args.boundary_sy].to_crs(CRS_FT)
    print("catchments", c.groupby("level").size().to_dict())
    j = gpd.sjoin(
        b[["geoid20", "pop20", "geometry"]],
        c[["catchment_id", "school_id", "level", "geometry"]],
        predicate="within",
    )
    j[["geoid20", "pop20", "catchment_id", "school_id", "level"]].to_parquet(
        work / "block_catchment.parquet"
    )
    c[c["level"].isin(["MS", "HS"])][
        ["catchment_id", "school_id", "level", "name", "geometry"]
    ].to_parquet(work / "catchments_ms_hs.parquet")
    pts = b.to_crs("EPSG:4326")
    gpd.GeoDataFrame(
        {"id": pts["geoid20"], "pop20": pts["pop20"]},
        geometry=pts.geometry,
        crs="EPSG:4326",
    ).to_parquet(work / "origins.parquet")

    attr = pd.read_parquet(core / "school_year_attr.parquet")
    s = schools_table(attr, args.sy).merge(
        school_levels(pd.read_parquet(core / "enrollment.parquet"), args.sy),
        on="school_id",
        how="outer",
    )
    ph = pd.read_parquet(core / "school_placeholder.parquet")[["school_id", "kind"]]
    s = s.merge(ph, on="school_id", how="outer")  # placeholders may have no point
    s["location_override"] = False
    if args.location_overrides:
        o = pd.read_csv(args.location_overrides, dtype={"school_id": str}).set_index("school_id")
        m = s["school_id"].isin(o.index)
        s.loc[m, "lat"] = s.loc[m, "school_id"].map(o["lat"])
        s.loc[m, "lon"] = s.loc[m, "school_id"].map(o["lon"])
        s.loc[m, "location_override"] = True
        print("location overrides applied:", int(m.sum()))
    ok = s["lat"].notna()
    s["dest_id"] = None
    s.loc[ok, "dest_id"] = (
        s.loc[ok, "school_id"]
        + "@"
        + s.loc[ok, "lat"].map("{:.6f}".format)
        + ","
        + s.loc[ok, "lon"].map("{:.6f}".format)
    )
    s.to_parquet(work / "schools.parquet")

    flow = pd.read_parquet(core / "catchment_flow.parquet")
    flow = flow[flow["sy"] == args.sy]
    flow.to_parquet(work / "flow.parquet")
    print("flow students", flow["count"].sum(), "rows", len(flow))

    # destinations: every MS/HS catchment school and every located school serving grades 5-12
    need = set(c.loc[c["level"].isin(["MS", "HS"]), "school_id"])
    serves = (s["enroll_g712"] > 0) | (s["enroll_g56"] > 0)
    need |= set(s.loc[serves & s["school_level"].isin(SERVED), "school_id"])
    d = s[s["school_id"].isin(need)]
    print("destinations needed", len(d), "without a point", int(d["lat"].isna().sum()))
    d = d.dropna(subset=["lat", "lon"])
    gpd.GeoDataFrame(
        {"id": d["dest_id"], "school_id": d["school_id"]},
        geometry=gpd.points_from_xy(d["lon"], d["lat"]),
        crs="EPSG:4326",
    ).to_parquet(work / "destinations.parquet")
    print("destinations written", len(d))

    corrected = s[s["correction_id"].notna() & s["school_id"].isin(need)]
    manifest["inputs"] = {
        "school_repo_commit": subprocess.run(
            ["git", "-C", str(args.school_repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "sy": args.sy,
        "boundary_sy": args.boundary_sy,
        "populated_blocks": len(b),
        "population_2020": int(b["pop20"].sum()),
        "flow_students": float(flow["count"].sum()),
        "flow_rows": len(flow),
        "destinations": len(d),
        "corrected_school_points": corrected[["school_id", "name", "correction_id"]].to_dict(
            "records"
        ),
        "location_overrides": str(args.location_overrides) if args.location_overrides else None,
    }


def main() -> None:
    args = parse_args()
    args.data_dir = args.data_dir.resolve()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    mpath = args.data_dir / "manifest.json"
    manifest = {}
    if "network" in args.steps:
        step_network(args, manifest)
    if "inputs" in args.steps:
        step_inputs(args, manifest)
    for step in args.steps:
        manifest[f"{step}_prepared"] = dt.datetime.now().isoformat(timespec="seconds")
    merged = json.loads(mpath.read_text()) if mpath.exists() else {}
    merged.update(manifest)  # keep what other steps recorded
    mpath.write_text(json.dumps(merged, indent=1, default=str))
    print("wrote", mpath)


if __name__ == "__main__":
    main()
