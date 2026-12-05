"""Describe what changed between two versions of septa-regional-rail-stations.csv, as Markdown.

Usage: python diff.py OLD.csv NEW.csv

Rows are matched on line and station name (Line_Name, Station_Name), which together are unique.
Prints stations added and removed, and for each changed station the columns that changed, with old
and new values. Standard library only. Used by .github/workflows/septa-rr-stations-update.yml for the
pull request description.
"""
import csv
import sys
from pathlib import Path

KEY = ("Line_Name", "Station_Name")
SHOW = 8  # most changed columns listed per station; the rest are counted


def load(path):
    if not Path(path).exists() or Path(path).stat().st_size == 0:
        return {}, []
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return {tuple(r[k] for k in KEY): r for r in rows}, list(rows[0]) if rows else []


def main(old_path, new_path):
    old, old_cols = load(old_path)
    new, new_cols = load(new_path)
    out = []
    if old_cols != new_cols:
        added = [c for c in new_cols if c not in old_cols]
        gone = [c for c in old_cols if c not in new_cols]
        out.append(f"- **Columns changed.** Added: {', '.join(added) or 'none'}. Removed: {', '.join(gone) or 'none'}.")
    name = lambda k: f"{k[1]} ({k[0]})"  # noqa: E731
    out += [f"- **Added** {name(k)}" for k in new if k not in old]
    out += [f"- **Removed** {name(k)}" for k in old if k not in new]
    changed = 0
    for k in new:
        if k not in old:
            continue
        cols = [c for c in new_cols if c in old[k] and old[k][c] != new[k][c]]
        if not cols:
            continue
        changed += 1
        parts = [f"{c} `{old[k][c] or 'blank'}` → `{new[k][c] or 'blank'}`" for c in cols[:SHOW]]
        more = f"; and {len(cols) - SHOW} more columns" if len(cols) > SHOW else ""
        out.append(f"- {name(k)}: {'; '.join(parts)}{more}")
    print(f"{len(new)} rows (was {len(old)}); {changed} changed.\n")
    print("\n".join(out) if out else "- No change")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
