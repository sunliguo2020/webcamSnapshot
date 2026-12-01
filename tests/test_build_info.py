import json
import os
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from utils.build_info import APP_VERSION, _get_app_version, get_build_time


class BuildInfoTests(unittest.TestCase):
    def test_version_is_read_from_pyproject(self):
        self.assertEqual(APP_VERSION, "1.0.0")

    def test_source_run_is_marked_as_unpacked(self):
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(get_build_time(), "未打包")

    def test_frozen_run_reads_embedded_version(self):
        with TemporaryDirectory() as directory:
            metadata_path = os.path.join(directory, "build_info.json")
            with open(metadata_path, "w", encoding="utf-8") as metadata_file:
                json.dump({"version": "2.0.0"}, metadata_file)

            with patch.object(sys, "frozen", True, create=True), patch.object(
                sys, "_MEIPASS", directory, create=True
            ):
                self.assertEqual(_get_app_version(), "2.0.0")

    def test_frozen_run_reads_embedded_build_time(self):
        with TemporaryDirectory() as directory:
            metadata_path = os.path.join(directory, "build_info.json")
            with open(metadata_path, "w", encoding="utf-8") as metadata_file:
                json.dump(
                    {
                        "version": "1.0.0",
                        "build_time": "2026-12-01 19:10:00+08:00",
                    },
                    metadata_file,
                )

            with patch.object(sys, "frozen", True, create=True), patch.object(
                sys, "_MEIPASS", directory, create=True
            ):
                self.assertEqual(
                    get_build_time(),
                    "2026-12-01 19:10:00+08:00",
                )

    def test_frozen_run_rejects_invalid_metadata(self):
        with TemporaryDirectory() as directory:
            metadata_path = os.path.join(directory, "build_info.json")
            with open(metadata_path, "w", encoding="utf-8") as metadata_file:
                json.dump([], metadata_file)

            with patch.object(sys, "frozen", True, create=True), patch.object(
                sys, "_MEIPASS", directory, create=True
            ):
                with self.assertRaisesRegex(ValueError, "打包信息格式无效"):
                    get_build_time()


if __name__ == "__main__":
    unittest.main()
