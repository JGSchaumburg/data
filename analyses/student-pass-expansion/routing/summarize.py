"""Summarize the routed travel times into the published school-trip tables.

Reads <data-dir>/work (prep.py) and the matrices route.py wrote, spreads each 2025-26
home-catchment-to-school flow over the home catchment's populated blocks, and writes:

  school_trip_tiers.csv        students by tier, grade band, school level and sector
  within_1_5_miles.csv         share attending a school within 1.5 miles
  walk_and_saving_bands.csv    students by walk time and by minutes transit saves
  zone_travel_times.csv        part A: medians across catchments of the 1.5-mile zones
  catchment_zones.csv          part A per catchment (places, not students)
  school_summary.csv           per school: estimated students and travel-time medians
  separate_lines.csv           every flow student not routed, by reason (ties to the total)
  comparison.csv               (with --compare) published value vs rerun value

Every student count under 20 is suppressed, with complementary suppression so no hidden
count, and no count under 20 that is the difference of published counts, can be
recovered by subtraction. The per-trip allocations go to <data-dir>/work/alloc_<band>.parquet.

  uv run --no-project --with geopandas --with pyarrow python summarize.py \\
      --data-dir ../../../../student-pass-routing-data \\
      --compare ../../../datasets/philadelphia/student-pass-expansion

These are estimated trip lengths from where residents of each home catchment live, not
trips students take and not ridership.
"""

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

SMALL = 20
ZONE_FT = 7920  # 1.5 miles in EPSG:2272 feet (2,414 m)
ZONE_M = 2414
MAX_POP_MIN = 10  # blocks under this population are left out of zone maxima
TIERS = [
    ("low", 45, 15),
    ("medium", 30, 10),
    ("high", 20, 5),
]  # walk > X and saves >= Y
RULES = {
    "low": "walk over 45 min and transit saves 15+ min",
    "medium": "walk over 30 min and transit saves 10+ min",
    "high": "walk over 20 min and transit saves 5+ min",
}
SPEED_LABEL = {"walk48": "3.0 mph (4.8 km/h)", "walk40": "2.5 mph (4.0 km/h)"}
WALK_BANDS = [
    (-np.inf, 20, "under 20"),
    (20, 30, "20-30"),
    (30, 45, "30-45"),
    (45, 60, "45-60"),
    (60, np.inf, "over 60"),
]
SAVE_BANDS = [
    (-np.inf, 1, "under 1"),
    (1, 5, "1-5"),
    (5, 10, "5-10"),
    (10, 20, "10-20"),
    (20, 30, "20-30"),
    (30, np.inf, "30 or more"),
]
# Home catchment level to route from: the first one the catchment school has. The flow file
# has no grades and does not say which catchment a student is counted under.
ORIGIN_ORDER = {
    "g712": {
        "middle": ["MS", "ES", "HS"],
        "k_8": ["MS", "ES", "HS"],
        "6_12": ["HS", "MS", "ES"],
        "high": ["HS", "MS", "ES"],
        "k_12": ["HS", "MS", "ES"],
    },
    "g56": {
        "elementary": ["ES", "MS", "HS"],
        "k_8": ["MS", "ES", "HS"],
        "middle": ["MS", "ES", "HS"],
        "6_12": ["MS", "ES", "HS"],
        "k_12": ["MS", "ES", "HS"],
    },
}
BAND_LABEL = {"g712": "7-12", "g56": "5-6"}
SECTOR_LABEL = {
    "District": "district",
    "Charter": "charter",
    "Contracted": "contracted alternative",
}
MODES = ["walk48", "walk40", "walkdist", "transit"]


def parse_args():
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--data-dir", type=Path, required=True, help="folder prep.py and route.py wrote")
    p.add_argument(
        "--out",
        type=Path,
        help="where to write the tables (default: <data-dir>/summaries)",
    )
    p.add_argument(
        "--compare",
        type=Path,
        help="dataset folder with the published CSVs to compare against",
    )
    return p.parse_args()


# ---------------------------------------------------------------- inputs
def load_tt(work: Path, dest_ids: set[str]) -> pd.DataFrame:
    """Block x destination minutes by mode; NaN = over the mode's cap."""
    frames = []
    for mode in MODES:
        parts = []
        for meta in sorted((work / "tt" / mode).glob("*/batch.json")):
            if not json.loads(meta.read_text()).get("complete"):
                continue
            for p in sorted(meta.parent.glob("part_*.parquet")):
                d = pd.read_parquet(p)
                parts.append(d[d["to_id"].isin(dest_ids)])
        if not parts:
            raise SystemExit(f"no finished travel times for {mode}; run route.py")
        d = pd.concat(parts).drop_duplicates(["from_id", "to_id"]).set_index(["from_id", "to_id"])
        keep = {"travel_time": mode}
        if mode == "transit":
            keep["travel_time_p90"] = "transit_p90"
        frames.append(d[list(keep)].rename(columns=keep))
    tt = pd.concat(frames, axis=1).reset_index()
    missing = dest_ids - set(tt["to_id"])
    if missing:
        raise SystemExit(f"{len(missing)} destinations have no travel times: {sorted(missing)[:5]}")
    tt["walk_net_m"] = tt.pop("walkdist") * 20.0  # 1.2 km/h = 20 m per minute
    return tt.rename(columns={"from_id": "geoid20", "to_id": "dest_id"})


def straight_ft(origins: gpd.GeoSeries, schools: pd.DataFrame, geoids, school_ids) -> np.ndarray:
    sp = schools.dropna(subset=["lat", "lon"]).set_index("school_id")
    sg = gpd.GeoSeries(
        gpd.points_from_xy(sp["lon"], sp["lat"]), index=sp.index, crs="EPSG:4326"
    ).to_crs("EPSG:2272")
    o = origins.reindex(geoids)
    s = sg.reindex(school_ids)
    return np.hypot(o.x.to_numpy() - s.x.to_numpy(), o.y.to_numpy() - s.y.to_numpy())


# ---------------------------------------------------------------- allocation
def allocate(band, flow, schools, bc, tt, origins):
    s = schools.set_index("school_id")
    f = flow.copy()
    share = f"{band}_share"
    f["school_level"] = f["enrolled_school_id"].map(s["school_level"])
    f["share"] = f["enrolled_school_id"].map(s[share]).fillna(0)
    f["kind"] = f["enrolled_school_id"].map(s["kind"])
    f["sector"] = f["enrolled_school_id"].map(s["governance"])
    f["dest_id"] = f["enrolled_school_id"].map(s["dest_id"])
    order = ORIGIN_ORDER[band]
    lines = []

    def line(name, mask, est=True):
        sub = f[mask]
        lines.append(
            {
                "grade_band": BAND_LABEL[band],
                "line": name,
                "students_all_grades": sub["count"].sum(),
                "students_band_est": (sub["count"] * sub["share"]).sum() if est else np.nan,
            }
        )
        return mask

    cyber = line(
        "cyber charter (no daily trip to a building)",
        f["kind"] == "cyber charter",
        est=False,
    )
    noloc = line(
        "placeholder school with no location (charter or program outside the district "
        "list, non-public special education)",
        f["kind"].notna() & ~cyber & f["dest_id"].isna(),
        est=False,
    )
    rest = ~cyber & ~noloc
    in_scope = f["school_level"].isin(order) & (f["share"] > 0)
    line(
        f"enrolled school does not serve grades {BAND_LABEL[band]}",
        rest & ~in_scope,
        est=False,
    )
    scope = rest & in_scope
    line("school serves the grades but has no location", scope & f["dest_id"].isna())
    scope &= f["dest_id"].notna()
    line(
        "home catchment not available (address not placed)",
        scope & (f["catchment_status"] != "reported"),
    )
    line(
        "count missing in source",
        scope & (f["catchment_status"] == "reported") & f["count"].isna(),
    )
    cand = f[scope & (f["catchment_status"] == "reported") & f["count"].notna()].copy()
    have = bc.drop_duplicates(["school_id", "level"]).groupby("school_id")["level"].apply(set)
    cid = bc.drop_duplicates(["school_id", "level"]).set_index(["school_id", "level"])[
        "catchment_id"
    ]
    cand["origin_level"] = [
        next((lv for lv in order[sl] if lv in have.get(c, set())), None)
        for c, sl in zip(cand["catchment_school_id"], cand["school_level"])
    ]
    nob = cand["origin_level"].isna()
    line("home catchment school has no 2024-25 boundary", f.index.isin(cand.index[nob]))
    cand = cand[~nob].copy()
    # a sector too small to show is a separate line, so overall minus the others can't reveal it
    est = (cand["count"] * cand["share"]).groupby(cand["sector"]).sum()
    for sec in est.index[est.round() < SMALL]:
        line(
            f"{SECTOR_LABEL.get(sec, sec)} schools (too few students to tabulate)",
            f.index.isin(cand.index[cand["sector"] == sec]),
        )
        cand = cand[cand["sector"] != sec]
    cand["catchment_id"] = [cid[k] for k in zip(cand["catchment_school_id"], cand["origin_level"])]
    lines.append(
        {
            "grade_band": BAND_LABEL[band],
            "line": "routed from home catchment blocks",
            "students_all_grades": cand["count"].sum(),
            "students_band_est": (cand["count"] * cand["share"]).sum(),
        }
    )
    level_use = cand.groupby(["school_level", "origin_level"])["count"].sum()

    blk = bc[["catchment_id", "geoid20", "pop20"]].copy()
    blk["w"] = blk["pop20"] / blk.groupby("catchment_id")["pop20"].transform("sum")
    a = cand[
        [
            "catchment_school_id",
            "enrolled_school_id",
            "dest_id",
            "school_level",
            "sector",
            "origin_level",
            "catchment_id",
            "count",
            "share",
        ]
    ].merge(blk, on="catchment_id")
    a["n_all"] = a["count"] * a["w"]
    a["n"] = a["n_all"] * a["share"]
    a = a.merge(
        tt,
        on=["geoid20", "dest_id"],
        how="left",
        validate="many_to_one",
        indicator=True,
    )
    checks = {
        "routed_est": (cand["count"] * cand["share"]).sum(),
        "alloc_est": a["n"].sum(),
        "pairs_without_times": int((a.pop("_merge") != "both").sum()),
    }
    a["straight_ft"] = straight_ft(origins, schools, a["geoid20"], a["enrolled_school_id"])
    unknown = set(a["sector"]) - set(SECTOR_LABEL)
    if unknown:
        raise SystemExit(f"unexpected sectors {unknown}")
    return a, pd.DataFrame(lines), level_use, checks


# ---------------------------------------------------------------- measures
def saving(walk: pd.Series, transit: pd.Series) -> pd.Series:
    """Walk minus transit minutes. NaN walk (over 75) is over every threshold; NaN transit
    (over 90) is no saving."""
    return (walk.fillna(np.inf) - transit).where(transit.notna(), 0.0)


def tier_masks(a: pd.DataFrame, walk: str) -> dict:
    w, s = a[walk].fillna(np.inf), saving(a[walk], a["transit"])
    return {t: (w > wt) & (s >= sv) for t, wt, sv in TIERS}


def band_of(x: pd.Series, bands) -> pd.Series:
    out = pd.Series(None, index=x.index, dtype=object)
    for lo, hi, name in bands:
        out[(x >= lo) & ((x < hi) | (hi == np.inf))] = name  # top band includes over the cap
    return out


def wq(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Weighted quantile (lower); +inf for trips over the cap."""
    order = np.argsort(values, kind="stable")
    v, w = values[order], weights[order]
    cw = np.cumsum(w)
    return float(v[np.searchsorted(cw, q * cw[-1])])


def minutes(x: float, cap: int):
    return f">{cap}" if np.isinf(x) else x


# ---------------------------------------------------------------- suppression
class Cells:
    """Published and hidden counts plus additive relations (a total and its parts).

    A breach is a chain of single-relation subtractions from published counts that recovers a
    suppressed count, or a hidden (unpublished) count under 20. Each breach suppresses the
    smallest other published count in the relation, until none remain.
    """

    def __init__(self):
        self.v, self.hidden, self.rels = {}, set(), []

    def add(self, key, value, hidden=False):
        self.v[key] = float(value)
        if hidden:
            self.hidden.add(key)
        return key

    def rel(self, total, parts):
        """total = sum(parts)"""
        keys = [total] + list(parts)
        for k in keys:
            if k not in self.v:
                raise KeyError(k)
        self.rels.append(keys)

    def diff(self, big, small, name):
        """Register the hidden difference big - small (a real group of students)."""
        k = self.add(name, self.v[big] - self.v[small], hidden=True)
        self.rel(big, [small, k])
        return k

    def solve(self) -> set:
        sup = {k for k, x in self.v.items() if 0 < round(x) < SMALL and k not in self.hidden}
        sensitive = {k for k in self.hidden if 0 < round(self.v[k]) < SMALL}
        by_cell = {}
        for i, r in enumerate(self.rels):
            for k in r:
                by_cell.setdefault(k, []).append(i)
        while True:
            known = {k for k in self.v if k not in sup and k not in self.hidden}
            unknown_n = [sum(k not in known for k in r) for r in self.rels]
            queue = [i for i, n in enumerate(unknown_n) if n == 1]
            breach = None
            while queue and breach is None:
                i = queue.pop()
                unk = [k for k in self.rels[i] if k not in known]
                if len(unk) != 1:
                    continue
                k = unk[0]
                if k in sup or k in sensitive:
                    breach = self.rels[i]
                    break
                known.add(k)
                for j in by_cell[k]:
                    unknown_n[j] -= 1
                    if unknown_n[j] == 1:
                        queue.append(j)
            if breach is None:
                return sup
            cand = [k for k in breach if k not in sup and k not in self.hidden]
            if not cand:
                raise SystemExit(f"cannot protect relation {breach}")
            nonzero = [k for k in cand if round(self.v[k]) > 0] or cand  # a blank zero hides little
            sup.add(min(nonzero, key=lambda k: self.v[k]))


# ---------------------------------------------------------------- tables
def groups_of(a: pd.DataFrame, band: str):
    out = [("all", "all public", pd.Series(True, index=a.index))]
    for lv in ORIGIN_ORDER[band]:
        out.append(("school_level", lv, a["school_level"] == lv))
    for sec in [s for s in SECTOR_LABEL if s in set(a["sector"])]:
        out.append(("sector", SECTOR_LABEL[sec], a["sector"] == sec))
    return out


def build(allocs: dict, cells: Cells):
    tiers, within, bands, per_school = [], [], [], []
    for band, a in allocs.items():
        bl = BAND_LABEL[band]
        a = a.assign(w48=a["walk48"].fillna(np.inf), save=saving(a["walk48"], a["transit"]))
        groups = groups_of(a, band)
        tot = {}
        for gt, g, m in groups:
            tot[g] = cells.add((bl, "total", g), a.loc[m, "n"].sum())
        for gt in ["school_level", "sector"]:
            cells.rel(tot["all public"], [tot[g] for t, g, _ in groups if t == gt])
        # tiers: cumulative, so each step (medium-not-low etc.) is a hidden group
        tk = {}
        for speed in ["walk48", "walk40"]:
            masks = tier_masks(a, speed)
            for gt, g, m in groups:
                if speed == "walk40" and gt != "all":
                    continue
                for t, _, _ in TIERS:
                    tk[speed, g, t] = cells.add((bl, speed, g, t), a.loc[m & masks[t], "n"].sum())
                    tiers.append(
                        [
                            bl,
                            SPEED_LABEL[speed],
                            gt,
                            g,
                            tot[g],
                            t,
                            RULES[t],
                            tk[speed, g, t],
                        ]
                    )
                cells.diff(
                    tk[speed, g, "medium"],
                    tk[speed, g, "low"],
                    (bl, speed, g, "medium-low"),
                )
                cells.diff(
                    tk[speed, g, "high"],
                    tk[speed, g, "medium"],
                    (bl, speed, g, "high-medium"),
                )
                cells.diff(tot[g], tk[speed, g, "high"], (bl, speed, g, "none"))
        for t, _, _ in TIERS:
            cells.diff(
                tk["walk40", "all public", t],
                tk["walk48", "all public", t],
                (bl, "walk40-walk48", t),
            )
            for gt in ["school_level", "sector"]:
                cells.rel(
                    tk["walk48", "all public", t],
                    [tk["walk48", g, t] for x, g, _ in groups if x == gt],
                )
        if band == "g56":
            # Low end, as published: leave out students routed from a high school catchment
            # (6-12 and K-12 schools whose catchment school has no other catchment), and apply
            # the rest's tier shares to every routed student.
            keep = a["origin_level"] != "HS"
            masks = tier_masks(a, "walk48")
            g = "all public, excluding high school catchment routing"
            for t, _, _ in TIERS:
                share = a.loc[keep & masks[t], "n"].sum() / a.loc[keep, "n"].sum()
                hs = a.loc[~keep & masks[t], "n"].sum()
                k = cells.add((bl, "walk48", g, t), share * cells.v[tot["all public"]])
                if 0 < round(hs) < SMALL:  # the left-out group itself would be recoverable
                    k = None
                tiers.append(
                    [bl, SPEED_LABEL["walk48"], "all", g, tot["all public"], t, RULES[t], k]
                )
        # within 1.5 miles (denominator: every routed student)
        for gt, g, m in groups:
            sl = cells.add(
                (bl, "within_sl", g),
                a.loc[m & (a["straight_ft"] <= ZONE_FT), "n"].sum(),
            )
            net = cells.add(
                (bl, "within_net", g), a.loc[m & (a["walk_net_m"] <= ZONE_M), "n"].sum()
            )
            cells.diff(tot[g], sl, (bl, "beyond_sl", g))
            cells.diff(tot[g], net, (bl, "beyond_net", g))
            cells.add((bl, "sl_minus_net", g), cells.v[sl] - cells.v[net], hidden=True)
            cells.rel(sl, [net, (bl, "sl_minus_net", g)])
            within.append([bl, gt, g, tot[g], sl, net])
        for kind in ["within_sl", "within_net"]:
            for gt in ["school_level", "sector"]:
                cells.rel(
                    (bl, kind, "all public"),
                    [(bl, kind, g) for x, g, _ in groups if x == gt],
                )
        # walk-time and saving bands
        for measure, col, spec in [
            ("walk_minutes", "w48", WALK_BANDS),
            ("transit_saving_minutes", "save", SAVE_BANDS),
        ]:
            b = band_of(a[col], spec)
            keys = []
            for _, _, name in spec:
                keys.append(cells.add((bl, measure, name), a.loc[b == name, "n"].sum()))
                bands.append([bl, measure, name, keys[-1], tot["all public"]])
            cells.rel(tot["all public"], keys)
        # per school
        sch = []
        for sid, g in a.groupby("enrolled_school_id"):
            k = cells.add((bl, "school", sid), g["n"].sum())
            sch.append((sid, g["school_level"].iat[0], g["sector"].iat[0], k))
            w = g["n"].to_numpy(float)
            row = {
                "grade_band": bl,
                "school_id": sid,
                "school_level": g["school_level"].iat[0],
                "sector": SECTOR_LABEL.get(g["sector"].iat[0], g["sector"].iat[0]),
                "students_est": k,
            }
            for col, cap in [("walk48", 75), ("transit", 90)]:
                v = g[col].fillna(np.inf).to_numpy(float)
                row[f"{col}_median"] = minutes(wq(v, w, 0.5), cap)
                row[f"{col}_p90"] = minutes(wq(v, w, 0.9), cap)
            row["saving_median"] = wq(g["save"].to_numpy(float), w, 0.5)
            per_school.append(row)
        sdf = pd.DataFrame(sch, columns=["sid", "lv", "sec", "k"])
        cells.rel(tot["all public"], sdf["k"].tolist())
        for lv, x in sdf.groupby("lv"):
            cells.rel(tot[lv], x["k"].tolist())
        for sec, x in sdf.groupby("sec"):
            cells.rel(tot[SECTOR_LABEL[sec]], x["k"].tolist())
    return tiers, within, bands, per_school


def part_a(work: Path, tt: pd.DataFrame, bc, schools, origins):
    """1.5-mile zone around each MS and HS catchment school (places, not students)."""
    cat = gpd.read_parquet(work / "catchments_ms_hs.parquet")
    s = schools.set_index("school_id")
    rows = []
    for c in cat.itertuples():
        base = {
            "catchment_id": c.catchment_id,
            "school_id": c.school_id,
            "school_name": s["name"].get(c.school_id),
            "catchment_level": c.level,
        }
        if pd.isna(s["dest_id"].get(c.school_id)):
            rows.append(base | {"note": "no school location"})
            continue
        b = bc[bc["catchment_id"] == c.catchment_id][["geoid20", "pop20"]].copy()
        b["straight_ft"] = straight_ft(origins, schools, b["geoid20"], [c.school_id] * len(b))
        b = b.merge(tt[tt["dest_id"] == s["dest_id"][c.school_id]], on="geoid20", how="left")
        for method, mask in [
            ("straight_line", b["straight_ft"] <= ZONE_FT),
            ("walking_route", b["walk_net_m"] <= ZONE_M),
        ]:
            z = b[mask]
            r = base | {
                "distance_method": method,
                "blocks": len(z),
                "population_2020": int(z["pop20"].sum()),
                "pct_catchment_population": round(100 * z["pop20"].sum() / b["pop20"].sum(), 1),
            }
            if z.empty:
                rows.append(r | {"note": "no populated blocks in zone"})
                continue
            w = z["pop20"].to_numpy(float)
            big = (z["pop20"] >= MAX_POP_MIN).to_numpy()
            for m, cap in [
                ("walk48", 75),
                ("walk40", 75),
                ("transit", 90),
                ("transit_p90", 90),
            ]:
                v = z[m].fillna(np.inf).to_numpy(float)
                r[f"{m}_median"] = wq(v, w, 0.5)
                r[f"{m}_p90"] = wq(v, w, 0.9)
                r[f"{m}_max"] = v[big].max() if big.any() else np.nan
            faster = (z["transit"] < z["walk48"]) | (z["walk48"].isna() & z["transit"].notna())
            r["pct_population_transit_faster"] = round(
                100 * z.loc[faster, "pop20"].sum() / w.sum(), 1
            )
            rows.append(r)
    return pd.DataFrame(rows)


def zone_summary(pa: pd.DataFrame) -> list:
    out = []
    z = pa[pa["distance_method"] == "straight_line"].dropna(subset=["walk48_median"])
    for lvl, name in [("MS", "middle"), ("HS", "high")]:
        x = z[z["catchment_level"] == lvl]
        for m, label in [
            ("walk48", "walk 3.0 mph"),
            ("walk40", "walk 2.5 mph"),
            ("transit", "transit"),
        ]:
            out.append(
                [name, len(x), label]
                + [float(np.median(x[f"{m}_{s}"].astype(float))) for s in ["median", "p90", "max"]]
            )
    return out


# ---------------------------------------------------------------- output helpers
def show(cells, sup, key):
    return "" if key is None or key in sup else int(round(cells.v[key]))


def pct(cells, sup, key, den):
    if key is None or key in sup or den in sup or cells.v[den] == 0:
        return ""
    return round(100 * cells.v[key] / cells.v[den], 1)


def compare(pub_dir: Path, out: Path) -> pd.DataFrame:
    rows = []

    def add(file, keycols, cols):
        p = pd.read_csv(pub_dir / file, dtype=str).fillna("")
        r = pd.read_csv(out / file, dtype=str).fillna("")
        m = p.merge(r, on=keycols, how="left", suffixes=("_published", "_rerun"))
        for _, x in m.iterrows():
            for c in cols:
                pv, rv = x[f"{c}_published"], x.get(f"{c}_rerun", "")
                if pv == "":
                    continue
                rv = "" if pd.isna(rv) else rv
                try:
                    d = round(float(rv) - float(pv), 1)
                except ValueError:
                    d = ""
                rows.append(
                    {
                        "file": file,
                        "row": " | ".join(x[k] for k in keycols),
                        "column": c,
                        "published": pv,
                        "rerun": rv,
                        "difference": d,
                    }
                )

    add(
        "school_trip_tiers.csv",
        ["grade_band", "walk_speed", "group_type", "group", "tier"],
        ["group_students_est", "students_est", "pct_of_group"],
    )
    add(
        "within_1_5_miles.csv",
        ["grade_band", "group_type", "group"],
        ["group_students_est", "pct_within_straight_line", "pct_within_walking_route"],
    )
    add(
        "walk_and_saving_bands.csv",
        ["grade_band", "measure", "band"],
        ["students_est", "pct_of_grade_band"],
    )
    add(
        "zone_travel_times.csv",
        ["catchment_level", "mode"],
        ["catchments", "median_minutes", "p90_minutes", "max_minutes"],
    )
    return pd.DataFrame(rows)


def write(df: pd.DataFrame, path: Path):
    df.to_csv(path, index=False, lineterminator="\n")
    print("wrote", path.name, len(df))


def main() -> None:
    args = parse_args()
    data = args.data_dir.resolve()
    work = data / "work"
    out = (args.out or data / "summaries").resolve()
    out.mkdir(parents=True, exist_ok=True)
    schools = pd.read_parquet(work / "schools.parquet")
    flow = pd.read_parquet(work / "flow.parquet")
    bc = pd.read_parquet(work / "block_catchment.parquet")
    origins = (
        gpd.read_parquet(work / "origins.parquet").to_crs("EPSG:2272").set_index("id").geometry
    )
    dests = pd.read_parquet(work / "destinations.parquet")
    tt = load_tt(work, set(dests["id"]))
    print("travel-time pairs", len(tt))

    allocs, lines, checks = {}, [], {}
    for band in ["g712", "g56"]:
        a, ln, level_use, ck = allocate(band, flow, schools, bc, tt, origins)
        a.to_parquet(work / f"alloc_{band}.parquet")
        allocs[band], checks[band] = a, ck
        lines.append(ln)
        print(band, {k: round(v, 3) for k, v in ck.items()})
        if ck["pairs_without_times"]:
            print(f"WARNING: {ck['pairs_without_times']} allocated rows have no routed pair")
        print(level_use.to_string())

    cells = Cells()
    tiers, within, bands, per_school = build(allocs, cells)
    # separate lines: all-grade counts, adding up to the flow file's total
    ln = pd.concat(lines, ignore_index=True)
    for bl, x in ln.groupby("grade_band"):
        keys = [cells.add((bl, "line", r.line), r.students_all_grades) for r in x.itertuples()]
        cells.add((bl, "flow_total"), flow["count"].sum())
        cells.rel((bl, "flow_total"), keys)
    sup = cells.solve()
    print("suppressed cells", len(sup))

    write(
        pd.DataFrame(
            [
                r[:4]
                + [
                    show(cells, sup, r[4]),
                    r[5],
                    r[6],
                    show(cells, sup, r[7]),
                    pct(cells, sup, r[7], r[4]),
                ]
                for r in tiers
            ],
            columns=[
                "grade_band",
                "walk_speed",
                "group_type",
                "group",
                "group_students_est",
                "tier",
                "rule",
                "students_est",
                "pct_of_group",
            ],
        ),
        out / "school_trip_tiers.csv",
    )
    write(
        pd.DataFrame(
            [
                r[:3]
                + [
                    show(cells, sup, r[3]),
                    pct(cells, sup, r[4], r[3]),
                    pct(cells, sup, r[5], r[3]),
                ]
                for r in within
            ],
            columns=[
                "grade_band",
                "group_type",
                "group",
                "group_students_est",
                "pct_within_straight_line",
                "pct_within_walking_route",
            ],
        ),
        out / "within_1_5_miles.csv",
    )
    write(
        pd.DataFrame(
            [r[:3] + [show(cells, sup, r[3]), pct(cells, sup, r[3], r[4])] for r in bands],
            columns=[
                "grade_band",
                "measure",
                "band",
                "students_est",
                "pct_of_grade_band",
            ],
        ),
        out / "walk_and_saving_bands.csv",
    )
    ps = pd.DataFrame(per_school)
    names = schools.set_index("school_id")["name"]
    ps.insert(2, "school_name", ps["school_id"].map(names))
    small = ps["students_est"].map(lambda k: cells.v[k] < SMALL)
    ps["students_est"] = ps["students_est"].map(lambda k: show(cells, sup, k))
    stat_cols = [c for c in ps.columns if c.endswith(("_median", "_p90"))]
    ps[stat_cols] = ps[stat_cols].astype(object)
    ps.loc[small, stat_cols] = ""
    write(
        ps.sort_values(["grade_band", "school_level", "school_id"]),
        out / "school_summary.csv",
    )
    ln["students_all_grades"] = [
        show(cells, sup, (r.grade_band, "line", r.line)) for r in ln.itertuples()
    ]
    ln["students_band_est"] = [
        ""
        if pd.isna(r.students_band_est)
        or r.students_all_grades == ""
        or r.students_band_est < SMALL
        else int(round(r.students_band_est))
        for r in ln.itertuples()
    ]
    write(ln, out / "separate_lines.csv")

    pa = part_a(work, tt, bc, schools, origins)
    write(pa, out / "catchment_zones.csv")
    write(
        pd.DataFrame(
            zone_summary(pa),
            columns=[
                "catchment_level",
                "catchments",
                "mode",
                "median_minutes",
                "p90_minutes",
                "max_minutes",
            ],
        ),
        out / "zone_travel_times.csv",
    )
    if args.compare:
        cmp = compare(args.compare.resolve(), out)
        write(cmp, out / "comparison.csv")
        diff = cmp[cmp["difference"].astype(str).ne("0.0") & cmp["difference"].astype(str).ne("0")]
        print(f"compared {len(cmp)} published values; {len(diff)} differ")


if __name__ == "__main__":
    main()
