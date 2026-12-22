import importlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

download = importlib.import_module("01_download")


class DownloadTests(unittest.TestCase):
    def test_resume_and_restart(self):
        for status in (206, 200):
            with tempfile.TemporaryDirectory() as tmp, patch.object(download.requests, "get") as get:
                path = Path(tmp) / "test.part"
                path.write_bytes(b"abc")
                response = get.return_value.__enter__.return_value
                response.status_code = status
                response.headers = {"Content-Range": "bytes 3-5/6"}
                response.iter_content.return_value = [b"def" if status == 206 else b"abcdef"]
                download.transfer({"size": 6, "url": "test"}, path)
                self.assertEqual(get.call_args.kwargs["headers"]["Range"], "bytes=3-")
                self.assertEqual(path.read_bytes(), b"abcdef")

    def test_checksum_and_skip(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(download, "ORIGINAL_DIR", Path(tmp)), \
                patch.object(download, "transfer") as transfer:
            item = {"name": "sample.parquet", "size": 3,
                    "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}
            path = Path(tmp) / item["name"]
            path.write_bytes(b"abc")
            download.download(item)
            path.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                download.download(item)
            transfer.assert_not_called()

    def test_project_budget(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(download, "TRAINING_DIR", Path(tmp) / "training"):
            with self.assertRaises(OSError):
                download.check_space(download.PROJECT_BUDGET_BYTES)
