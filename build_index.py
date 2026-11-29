"""
Builds station_index.json, the list the station picker shows: one entry per MTA
station complex, from stations.json (run build_stations.py first).

    python build_index.py

Stations are grouped only by the MTA's transfer data, never by matching names,
so stations that merely share a name stay separate. Boroughs and old URL names
already in station_index.json are carried over.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
MTA_PATH = HERE / "stations.json"
OUT = HERE / "station_index.json"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def build(stations, previous):
    """Return the index entries. `previous` is the last index, or an empty list."""
    boroughs, aliases = {}, {}
    for old in previous:
        for mid in old["mta_ids"]:
            if old.get("borough"):
                boroughs.setdefault(mid, old["borough"])
        for alias in old.get("aliases", []):
            aliases.setdefault(alias, set()).update(old["mta_ids"])

    groups = {}
    for s in stations:
        groups.setdefault(s["complex"], []).append(s)

    index = []
    for members in groups.values():
        members.sort(key=lambda s: s["id"])
        name = " / ".join(dict.fromkeys(s["name"] for s in members))
        routes = sorted({r for s in members for r in s["routes"]})
        ids = [s["id"] for s in members]
        index.append({
            "id": slug(f"{name} {' '.join(routes)}"),
            "name": name,
            "borough": next((boroughs[i] for i in ids if i in boroughs), ""),
            "lines": routes,
            "mta_ids": ids,
            "aliases": sorted(a for a, old_ids in aliases.items() if old_ids <= set(ids)),
        })
    index.sort(key=lambda e: (e["name"], e["lines"]))

    seen = set()
    for e in index:
        if e["id"] in seen:
            e["id"] = f"{e['id']}-{e['mta_ids'][0].lower()}"
        seen.add(e["id"])
    return index


def main():
    stations = json.loads(MTA_PATH.read_text(encoding="utf-8"))
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    index = build(stations, previous)
    OUT.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {len(index)} entries covering {len(stations)} stations to {OUT}")


if __name__ == "__main__":
    main()
