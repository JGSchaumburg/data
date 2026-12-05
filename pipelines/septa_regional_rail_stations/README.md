# SEPTA Regional Rail stations

Pulls SEPTA's public Regional Rail Stations layer (ArcGIS FeatureServer) into
`datasets/septa-region/septa-regional-rail-stations/`.

- **Run:** `python fetch.py ../../datasets/septa-region/septa-regional-rail-stations/septa-regional-rail-stations.csv`
  Standard library only. It checks the row count against the server's own count
  and sorts rows so reruns diff cleanly.
- **Source layer:** `services2.arcgis.com/9U43PSoL47wawX5S/.../Regional_Rail_Stations/FeatureServer/0`

**Monthly update.** [`.github/workflows/septa-rr-stations-update.yml`](../../.github/workflows/septa-rr-stations-update.yml) runs `fetch.py` on the 3rd of every month. If any row changed, it rebuilds the [Regional Rail station districts](../regional_rail_station_districts/) and the Accelerate files (through [`../septa_gtfs_update/rebuild.sh`](../septa_gtfs_update/rebuild.sh)), dates the two dataset READMEs, and opens one pull request for review. [`diff.py`](diff.py) writes the list of changed stations and columns for its description. Nothing is pushed to `main`.
