"""Build the school-trip, scenario and catchment CSVs in
datasets/philadelphia/student-pass-expansion.

Travel-time summaries are copied from the r5py routing run in ../routing (see its
README), and the combined grade 5-12 tiers are computed from them. Scenarios are
computed here from one formula. The catchment breakdown is regenerated from the Philly School Data Explorer's
core tables (catchment_flow, school_year_attr, school_placeholder).

    pip install duckdb pandas
    python build_dataset_files.py --core <dir> --routing <summaries dir>

<dir> is either a built checkout's core/ folder, or a folder holding the
core__catchment_flow.parquet, core__school_year_attr.parquet and
core__school_placeholder.parquet assets from a release of
https://github.com/jongeeting/philly-school-data-explorer (v0.2.0 or later).
"""

import argparse
import csv
import shutil
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
parser.add_argument("--core", type=Path, required=True, help="folder with the school data core tables")
parser.add_argument(
    "--routing", type=Path, required=True,
    help="folder of summaries written by ../routing/summarize.py",
)
parser.add_argument(
    "--out", type=Path, default=HERE.parents[2] / "datasets/philadelphia/student-pass-expansion"
)
args = parser.parse_args()
OUT = args.out


def core_table(name):
    for candidate in (args.core / f"{name}.parquet", args.core / f"core__{name}.parquet"):
        if candidate.exists():
            return candidate
    raise SystemExit(f"{name}.parquet (or core__{name}.parquet) not found in {args.core}")


def write(name, header, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- travel-time summaries
# Copied from the routing run's summaries (../routing/summarize.py writes them, with
# every count under 20 suppressed). The combined grade 5-12 file is computed from them.
RULES = {
    "low": "walk over 45 min and transit saves 15+ min",
    "medium": "walk over 30 min and transit saves 10+ min",
    "high": "walk over 20 min and transit saves 5+ min",
}
ROUTED = ["school_trip_tiers.csv", "within_1_5_miles.csv", "walk_and_saving_bands.csv",
          "zone_travel_times.csv"]
for name in ROUTED:
    src = args.routing / name
    if not src.exists():
        raise SystemExit(f"{name} not found in {args.routing}; run ../routing/summarize.py first")
    shutil.copyfile(src, OUT / name)

WALK = "3.0 mph (4.8 km/h)"
tier_n = {}
with open(OUT / "school_trip_tiers.csv", newline="") as f:
    for r in csv.DictReader(f):
        if r["walk_speed"] == WALK and r["group_type"] == "all":
            tier_n[(r["grade_band"], r["group"], r["tier"])] = int(r["students_est"])
            if r["group"] == "all public":
                tier_n[(r["grade_band"], "total")] = int(r["group_students_est"])

# Combined 5-12 estimate: non-public assumed to match grade 7-12 public shares. The low
# end leaves out grade 5-6 students routed from high school catchments (6-12 and K-12
# schools with no other catchment) and applies the remaining students' shares to all.
NP = 19284
LOW_END = "all public, excluding high school catchment routing"
comb = []
for t in ["low", "medium", "high"]:
    g712 = tier_n[("7-12", "all public", t)]
    g56 = tier_n[("5-6", "all public", t)]
    g56_low = tier_n[("5-6", LOW_END, t)]
    np_est = round(NP * g712 / tier_n[("7-12", "total")])
    comb.append([t, RULES[t], g712, g56_low, g56, np_est,
                 g712 + g56_low + np_est, g712 + g56 + np_est])
write(
    "school_trip_tiers_5_12.csv",
    ["tier", "rule", "grades_7_12_public", "grades_5_6_public_low_end",
     "grades_5_6_public_high_end", "nonpublic_5_12_assumed", "total_5_12_low_end",
     "total_5_12_high_end"],
    comb,
)

# ---------------------------------------------------------------- eligibility scenarios
POOL = {"7-12": 83399 + 14674, "5-6": 27893 + 4610}
WITHIN = {"7-12": 0.40, "5-6": 0.64}
ACTIVE, REL_WITHIN, RATE, SUMMER = 0.57, 0.50, 110.20, 0.53
CURRENT = 30150580
groups = {}
for band in POOL:
    groups[(band, "beyond")] = POOL[band] * (1 - WITHIN[band])
    groups[(band, "within")] = POOL[band] * WITHIN[band]
steps = [
    ("current_pool", "Grades 7-12, keep 1.5-mile rule (today's pool)", [("7-12", "beyond")]),
    ("add_56_keep_rule", "Add grades 5-6, keep 1.5-mile rule",
     [("7-12", "beyond"), ("5-6", "beyond")]),
    ("remove_rule_712", "Grades 7-12, remove 1.5-mile rule",
     [("7-12", "beyond"), ("7-12", "within")]),
    ("add_56_rule_remove_712", "Add 5-6 with rule; remove rule for 7-12",
     [("7-12", "beyond"), ("5-6", "beyond"), ("7-12", "within")]),
    ("all_512_no_rule", "Grades 5-12, remove 1.5-mile rule", list(groups)),
]
scen = []
for key, label, on in steps:
    elig = sum(groups[g] for g in on)
    cards = sum(groups[g] * ACTIVE * (REL_WITHIN if g[1] == "within" else 1) for g in on)
    m = cards * RATE
    scen.append([key, label, round(elig), round(cards), RATE, round(m * 12),
                 round(m * (10 + 2 * SUMMER)), round(m * 10)])
same = POOL["7-12"] + POOL["5-6"]
m = same * ACTIVE * RATE
scen.append(["all_512_no_rule_same_use", "Grades 5-12, no rule, students near school ride as much",
             same, round(same * ACTIVE), RATE, round(m * 12), round(m * (10 + 2 * SUMMER)),
             round(m * 10)])
write(
    "eligibility_scenarios.csv",
    ["scenario", "label", "eligible_students", "active_cards_monthly", "monthly_rate",
     "total_all_12_months", "total_reduced_summer", "total_school_year_only"],
    scen,
)

# ---------------------------------------------------------------- corrected cost scenarios
def cost(cards, rate, months, summer):
    return cards * rate * (months + (12 - months) * summer)


sc = {s[0]: s for s in scen}
rows = [
    ["current_program", 34030, 88.60, 10, 0, CURRENT, 0, "Actual FY billing (Exhibit A)"],
    ["exhibit_a", 71036, 110.20, 12, 1.00, 93938641, 93938641 - CURRENT,
     "SDP estimate as printed in Exhibit A; 71,036 x $110.20 x 12 = $93,938,006"],
]
for key, cards, rate, months, summer, note in [
    ("school_year_only", 71036, 110.20, 10, 0, "No summer billing"),
    ("full_year_reduced_summer", 71036, 110.20, 10, 0.53, "Summer at 53% of school-year level"),
    ("current_rate_12mo", 71036, 88.60, 12, 1.00, "Keep current rate"),
    ("current_rate_10mo", 71036, 88.60, 10, 0, "Current rate, school year only"),
    ("discount_25pct_12mo", 71036, 87.00, 12, 1.00, "25% off $116 retail"),
]:
    t = round(cost(cards, rate, months, summer))
    rows.append([key, cards, rate, months, summer, t, t - CURRENT, note])
t = 130576 * 505
rows.append(["flat_505_all_512", "", "", "", "", t, t - CURRENT,
             "Flat $505 per eligible student per year (current $30,150,580 / 59,706), "
             "all 130,576 grade 5-12 students"])
for key in ["add_56_keep_rule", "remove_rule_712"]:
    s = sc[key]
    t = s[5]  # same total as eligibility_scenarios.csv (all 12 months)
    rows.append([key, s[3], 110.20, 12, 1.00, t, t - CURRENT,
                 f"{s[1]}; active cards from eligibility_scenarios.csv (57% beyond 1.5 mi, "
                 "50% of that within)"])
write(
    "cost_scenarios.csv",
    ["scenario", "active_cards_monthly", "monthly_rate", "months_billed", "summer_factor",
     "total_annual", "additional_over_current", "notes"],
    rows,
)

# ---------------------------------------------------------------- catchment destinations
c = duckdb.connect()
d = c.sql(f"""
with f as (select * from '{core_table("catchment_flow")}'
           where sy=2026 and catchment_status='reported'),
a as (select school_id, name, level, governance, admission_type
      from '{core_table("school_year_attr")}' where sy=2026),
p as (select school_id, kind from '{core_table("school_placeholder")}')
select ca.level catchment_level, ca.name catchment_school, f.count,
 case when f.enrolled_school_id=f.catchment_school_id then 'own_catchment_school'
      when p.kind='cyber charter' then 'cyber_charter'
      when p.kind is not null then 'outside_district_list'
      when ea.governance='Charter' then 'philadelphia_charter'
      when ea.admission_type='Alternative' then 'alternative'
      when ea.admission_type='Virtual' then 'district_virtual'
      when ea.admission_type='Catchment' then 'other_district_neighborhood'
      when ea.admission_type='Criteria-Based' then 'district_criteria_based'
      when ea.admission_type='Citywide' then 'district_citywide'
      else 'outside_district_list' end dest
from f join a ca on ca.school_id=f.catchment_school_id
left join a ea on ea.school_id=f.enrolled_school_id
left join p on p.school_id=f.enrolled_school_id
where ca.level in ('High','Middle')
""").df()
cols = ["own_catchment_school", "other_district_neighborhood", "district_criteria_based",
        "district_citywide", "philadelphia_charter", "cyber_charter", "district_virtual",
        "alternative", "outside_district_list"]
w = d.pivot_table(index=["catchment_level", "catchment_school"], columns="dest", values="count",
                  aggfunc="sum", fill_value=0).reindex(columns=cols, fill_value=0)
out = []
for (lvl, name), r in w.sort_index().iterrows():
    v = {k: float(r[k]) for k in cols}
    total = sum(v.values())
    sup = {k for k in cols if 0 < v[k] < 20}
    if len(sup) == 1:  # one hidden cell could be recovered from the total
        rest = sorted((k for k in cols if k not in sup and v[k] > 0), key=lambda k: v[k])
        if rest:
            sup.add(rest[0])
    own = "suppressed" if "own_catchment_school" in sup else round(
        100 * v["own_catchment_school"] / total, 1)
    out.append([lvl.lower(), name, int(total)] + [
        "suppressed" if k in sup else int(v[k]) for k in cols] + [own])
write(
    "catchment_destinations.csv",
    ["catchment_level", "catchment_school", "resident_students"] + cols
    + ["pct_own_catchment_school"],
    out,
)
print("wrote", sorted(p.name for p in OUT.glob("*.csv")))
