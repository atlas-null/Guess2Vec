import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agriculture_categories as api


class CategoryTests(unittest.TestCase):
    def test_cycle_overlap_and_depth(self):
        def child(name):
            return dict(ns=14, title="Category:" + name)

        def article(key):
            return dict(ns=0, pageid=key, title=str(key))

        graph = {
            "Agriculture": [article(1), child("Crops"), child("Agricultural economists")],
            "Crops": [article(1), article(2), child("Agriculture"), child("Fruit crops")],
        }
        with patch.object(api, "cached_rows", side_effect=lambda s,n,d: graph[n]) as read:
            data = api.crawl(None, None, 1, 10, ["Agriculture"], lambda k: k == "1")
        self.assertEqual(read.call_count, 2)
        self.assertEqual(data["matched"], 1)
        self.assertEqual(data["pages"]["1"]["categories"], ["Agriculture", "Crops"])
        self.assertEqual(data["pages"]["2"]["depth"], 1)
        self.assertEqual(data["excluded"]["Fruit crops"], "depth limit")
        self.assertEqual(data["excluded"]["Agricultural economists"], "outside scope")

    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(api, "members", return_value=[]) as fetch:
            for _ in range(2):
                self.assertEqual(api.cached_rows(object(), "Agriculture", Path(tmp)), [])
            fetch.assert_called_once()

    def test_publish_matched_only(self):
        data = {"pages": {str(i): dict(in_snapshot=i != 0, depth=i) for i in range(4)}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(api, "CACHE", Path(tmp)/"active.json"):
            api.publish(data, 2)
            with self.assertRaises(ValueError):
                api.publish(data, 4)
            self.assertEqual(set(json.loads(api.CACHE.read_text())["pages"]), {"1", "2"})

    def test_partial_cache_does_not_request_missing_branches(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(api, "members") as fetch:
            result = api.crawl(None, Path(tmp), 2, 10, ["Agriculture"], lambda k: True)
        fetch.assert_not_called()
        self.assertEqual(result["excluded"]["Agriculture"], "not fetched")
