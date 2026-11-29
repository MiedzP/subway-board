"""Checks the station picker data and the arrivals lookup. No network needed.

    python -m unittest discover -s tests
"""

import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from google.transit import gtfs_realtime_pb2

import build_index
import server

STATIONS = json.loads((ROOT / "stations.json").read_text(encoding="utf-8"))
INDEX = json.loads((ROOT / "station_index.json").read_text(encoding="utf-8"))


def entry_for(station_id):
    return next(e for e in INDEX if station_id in e["mta_ids"])


class IndexTest(unittest.TestCase):
    def test_every_station_is_in_exactly_one_entry(self):
        listed = [i for e in INDEX for i in e["mta_ids"]]
        self.assertEqual(sorted(listed), sorted(s["id"] for s in STATIONS))

    def test_entries_follow_mta_complexes(self):
        group = {s["id"]: s["complex"] for s in STATIONS}
        for e in INDEX:
            self.assertEqual(len({group[i] for i in e["mta_ids"]}), 1, e["name"])

    def test_ids_and_aliases_are_unique(self):
        keys = [e["id"] for e in INDEX] + [a for e in INDEX for a in e["aliases"]]
        ids = [e["id"] for e in INDEX]
        self.assertEqual(len(ids), len(set(ids)))
        aliases = keys[len(ids):]
        self.assertEqual(len(aliases), len(set(aliases)))

    def test_index_matches_builder(self):
        self.assertEqual(build_index.build(STATIONS, INDEX), INDEX)

    def test_reported_mistakes(self):
        # Bleecker St pairs with Broadway-Lafayette, not the two "Broadway" stations.
        self.assertEqual(entry_for("637")["mta_ids"], ["637", "D21"])
        # 51 St pairs with Lexington Av/53 St, not 59 St.
        self.assertEqual(entry_for("630")["mta_ids"], ["630", "F11"])
        for station_id in ("D43", "724", "R25"):    # Coney Island, 5 Av, Cortlandt St
            entry_for(station_id)

    def test_same_name_stations_stay_separate(self):
        self.assertEqual(len({entry_for(i)["id"] for i in ("119", "624", "A18")}), 3)


class ArrivalsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.load_stations()

    def test_each_entry_shows_only_its_own_platforms(self):
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.header.gtfs_realtime_version = "2.0"
        soon = int(time.time()) + 300
        for n, platform in enumerate(p["stop_id"] for s in STATIONS for p in s["platforms"]):
            entity = feed.entity.add()
            entity.id = str(n)
            entity.trip_update.trip.route_id = platform
            stop = entity.trip_update.stop_time_update.add()
            stop.stop_id = platform
            stop.arrival.time = soon
        server._cache.update(at=time.time(), feeds=[feed], errors=[])

        by_id = {s["id"]: s for s in STATIONS}
        for e in server.INDEX:
            board = server.build_arrivals(e)
            expected = {p["stop_id"] for i in e["mta_ids"] for p in by_id[i]["platforms"]}
            shown = {t["route"] for d in board["directions"] for t in d["trains"]}
            self.assertEqual(shown, expected, e["name"])

    def test_old_links_resolve(self):
        for s in STATIONS:
            self.assertIn(s["id"], server.resolve_station(s["id"])["mta_ids"])
        for e in INDEX:
            for alias in e["aliases"]:
                self.assertEqual(server.resolve_station(alias)["id"], e["id"])


if __name__ == "__main__":
    unittest.main()
