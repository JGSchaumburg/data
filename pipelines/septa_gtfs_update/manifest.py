"""Write the list of every SEPTA GTFS release, with the size and SHA-256 GitHub records for its zip.

Source:   https://github.com/septadev/GTFS/releases, through the GitHub REST API (public; a token,
          if GITHUB_TOKEN is set, only raises the rate limit).
Produces: datasets/septa-region/septa-gtfs-releases/septa-gtfs-releases.csv, one row per release.
Run:      python manifest.py [OUTPUT_CSV]
          python manifest.py diff OLD_CSV NEW_CSV   (Markdown list of added, removed and changed releases)
Standard library only. Nothing is downloaded except the release list.

The file has no column that changes on its own (no "fetched at"), so rerunning it gives the same bytes
unless SEPTA adds, removes, renames or re-uploads a release. A changed row is a re-upload: the
schedule behind that tag is no longer the one earlier numbers were built from.
"""
import csv
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "datasets/septa-region/septa-gtfs-releases/septa-gtfs-releases.csv"
API = "https://api.github.com/repos/septadev/GTFS/releases?per_page=100&page={page}"
# Tags seen: v20150720 (date), v20160904.2 (date.reissue), v202611220 (date + reissue digit), and once
# V202405140 with a capital V.
TAG = re.compile(r"^[vV](\d{4})(\d{2})(\d{2})\.?(\d*)$")
FEED_ZIPS = ("gtfs_public.zip", "google_public.zip", "gtfs_pubilc.zip")  # the last two as SEPTA spelled them once each
COLUMNS = ["tag", "schedule_start", "reissue", "published_at", "asset", "asset_bytes", "asset_sha256",
           "asset_uploaded_at", "other_assets"]


def get(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "tfp-data-gtfs-manifest"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        return json.load(r)


def releases():
    out, page = [], 1
    while True:
        batch = get(API.format(page=page))
        if not batch:
            return out
        out += batch
        page += 1


def row(rel):
    m = TAG.match(rel["tag_name"])
    if not m:
        raise SystemExit(f"unexpected tag format: {rel['tag_name']!r}; add it to TAG in manifest.py")
    feeds = [a for a in rel["assets"] if a["name"] in FEED_ZIPS]
    if len(feeds) > 1:
        raise SystemExit(f"{rel['tag_name']}: more than one feed zip: {[a['name'] for a in feeds]}")
    a = feeds[0] if feeds else None
    digest = (a or {}).get("digest") or ""
    return dict(
        tag=rel["tag_name"],
        schedule_start=f"{m[1]}-{m[2]}-{m[3]}",
        reissue=m[4],
        published_at=rel["published_at"] or "",
        asset=a["name"] if a else "",
        asset_bytes=a["size"] if a else "",
        asset_sha256=digest.removeprefix("sha256:") if digest.startswith("sha256:") else "",
        asset_uploaded_at=a["updated_at"] if a else "",
        other_assets="; ".join(sorted(x["name"] for x in rel["assets"] if x is not a)),
    )


def main(out=OUT):
    rels = [r for r in releases() if not r["draft"]]
    rows = sorted((row(r) for r in rels), key=lambda r: (r["schedule_start"], r["published_at"], r["tag"]))
    if len({r["tag"] for r in rows}) != len(rows):
        raise SystemExit("duplicate tags in the release list")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with_sha = sum(bool(r["asset_sha256"]) for r in rows)
    print(f"{len(rows)} releases, {with_sha} with a SHA-256 from GitHub -> {out}")


def diff(old_csv, new_csv):
    """Markdown lines for releases added, removed or changed between two versions of the file."""
    load = lambda p: {r["tag"]: r for r in csv.DictReader(open(p, encoding="utf-8"))} if Path(p).exists() else {}  # noqa: E731
    old, new = load(old_csv), load(new_csv)
    lines = [f"- Added `{t}` (schedule starting {new[t]['schedule_start']})" for t in new if t not in old]
    lines += [f"- **Removed** `{t}`: SEPTA no longer lists this release" for t in old if t not in new]
    for t in new:
        if t in old and old[t] != new[t]:
            cols = [c for c in COLUMNS if old[t][c] != new[t][c]]
            what = "; ".join(f"{c} `{old[t][c] or 'blank'}` → `{new[t][c] or 'blank'}`" for c in cols)
            flag = "**Re-uploaded**" if {"asset_sha256", "asset_bytes", "asset_uploaded_at"} & set(cols) else "Changed"
            lines.append(f"- {flag} `{t}`: {what}")
    print("\n".join(lines) if lines else "- No change")


if __name__ == "__main__":
    if sys.argv[1:2] == ["diff"] and len(sys.argv) == 4:
        diff(sys.argv[2], sys.argv[3])
    elif len(sys.argv) <= 2 and sys.argv[1:2] != ["diff"]:
        main(*sys.argv[1:])
    else:
        sys.exit(__doc__)
