"""
Builds stations.json (every NYC subway station and its platforms) from the
MTA static GTFS schedule, with the routes that stop there and the MTA's
in-station transfer group ("complex"). Run once, and again when the schedule
changes, then run build_index.py.

    python build_stations.py                    # download from the MTA
    python build_stations.py gtfs_subway.zip    # use a local copy
"""

import csv
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

GTFS_URL = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip"
OUT = Path(__file__).resolve().parent / "stations.json"
# Shuttle and Staten Island route ids, shown the way station signs show them.
ROUTE_NAMES = {"GS": "S", "FS": "S", "H": "S", "SI": "SIR"}

# Optional friendly direction labels, keyed by "<station id>:<suffix>".
# Anything not listed gets "Northbound" / "Southbound" / the platform's own name.
LABEL_OVERRIDES = {
    "R04:N": "Toward Astoria / Ditmars Blvd",
    "R04:S": "Toward Manhattan",
}
SUFFIX_LABELS = {"N": "Northbound", "S": "Southbound", "E": "Eastbound", "W": "Westbound"}


def read_csv(z, name):
    return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"))


def routes_by_station(z, parent_of):
    """Return {parent station id: set of route names} from trips and stop_times."""
    trip_route = {t["trip_id"]: t["route_id"] for t in read_csv(z, "trips.txt")}
    routes = {}
    for st in read_csv(z, "stop_times.txt"):
        station = parent_of.get(st["stop_id"])
        if station:
            route = trip_route[st["trip_id"]]
            if route.endswith("X"):          # express variants: 6X -> 6
                route = route[:-1]
            routes.setdefault(station, set()).add(ROUTE_NAMES.get(route, route))
    return routes


def complexes(z, station_ids):
    """Group stations the MTA links with a transfer. Returns {station id: group id}."""
    root = {s: s for s in station_ids}

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    for t in read_csv(z, "transfers.txt"):
        a, b = t["from_stop_id"], t["to_stop_id"]
        if a in root and b in root:
            ra, rb = find(a), find(b)
            if ra != rb:
                root[max(ra, rb)] = min(ra, rb)    # lowest id names the group
    return {s: find(s) for s in station_ids}


def main():
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        print("Downloading MTA static GTFS…")
        with urllib.request.urlopen(GTFS_URL, timeout=120) as resp:
            data = resp.read()
    z = zipfile.ZipFile(io.BytesIO(data))
    stops = list(read_csv(z, "stops.txt"))

    parents = {r["stop_id"]: r for r in stops if r.get("location_type") == "1"}
    children = {}
    for r in stops:
        ps = r.get("parent_station")
        if ps in parents:
            children.setdefault(ps, []).append(r)

    parent_of = {c["stop_id"]: ps for ps, kids in children.items() for c in kids}
    routes = routes_by_station(z, parent_of)
    group = complexes(z, parents)

    stations = []
    for sid, p in sorted(parents.items(), key=lambda kv: kv[1]["stop_name"]):
        platforms = []
        for c in sorted(children.get(sid, []), key=lambda c: c["stop_id"]):
            suffix = c["stop_id"][len(sid):]  # e.g. "N", "S", or "" for a single-platform station
            key = f"{sid}:{suffix}"
            label = LABEL_OVERRIDES.get(key) or SUFFIX_LABELS.get(suffix, c["stop_name"])
            platforms.append({"stop_id": c["stop_id"], "label": label})
        stations.append({
            "id": sid,
            "name": p["stop_name"],
            "lat": float(p["stop_lat"]),
            "lon": float(p["stop_lon"]),
            "routes": sorted(routes.get(sid, [])),
            "complex": group[sid],
            "platforms": platforms,
        })

    OUT.write_text(json.dumps(stations, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(stations)} stations to {OUT}")


if __name__ == "__main__":
    main()
