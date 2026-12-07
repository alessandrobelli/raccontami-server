"""Run from the repository root with:  python -m unittest discover tests

The clean-up of a Windows app package's downloads (raccontami_sync/cleanup.py)."""

import tempfile
import unittest
from pathlib import Path

from raccontami_sync import cleanup


class TargetsTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.models = self.home / "models"
        for sub in ("packages/server", "onnx", "models/hf", "models/torch", "server-data/jobs"):
            (self.home / sub).mkdir(parents=True)
        self.own = {"HF_HOME": str(self.models / "hf"), "TORCH_HOME": str(self.models / "torch")}

    def targets(self, homes=None, with_data=False):
        return cleanup.targets(self.home, self.models, homes or self.own, self.home / "server-data", with_data)[0]

    def test_the_downloaded_packages_go(self):
        self.assertIn(self.home / "packages", self.targets())

    def test_the_models_in_the_servers_own_folder_go(self):
        self.assertIn(self.models / "hf", self.targets())

    def test_the_phone_models_go(self):
        self.assertIn(self.home / "onnx", self.targets())

    def test_the_stories_stay_unless_asked(self):
        self.assertNotIn(self.home / "server-data", self.targets())

    def test_the_stories_go_when_asked(self):
        self.assertIn(self.home / "server-data", self.targets(with_data=True))

    def test_a_cache_shared_with_other_programs_stays(self):
        shared = Path(tempfile.mkdtemp())
        self.assertNotIn(shared, self.targets(homes={**self.own, "HF_HOME": str(shared)}))

    def test_a_cache_shared_with_other_programs_is_named_as_kept(self):
        shared = Path(tempfile.mkdtemp())
        kept = cleanup.targets(self.home, self.models, {**self.own, "HF_HOME": str(shared)},
                               self.home / "server-data", False)[1]
        self.assertEqual([shared], kept)

    def test_what_is_not_there_is_not_listed(self):
        (self.home / "onnx").rmdir()
        self.assertNotIn(self.home / "onnx", self.targets())


class RemoveTest(unittest.TestCase):
    def test_the_folders_are_deleted(self):
        root = Path(tempfile.mkdtemp())
        (root / "a" / "b").mkdir(parents=True)
        (root / "a" / "b" / "f.bin").write_bytes(b"x")
        cleanup.remove([root / "a"])
        self.assertFalse((root / "a").exists())

    def test_what_could_not_be_deleted_is_returned(self):
        missing = Path(tempfile.mkdtemp()) / "gone"
        self.assertEqual([], cleanup.remove([missing]))


class SizeTest(unittest.TestCase):
    def test_the_bytes_of_every_file_are_added(self):
        root = Path(tempfile.mkdtemp())
        (root / "d").mkdir()
        (root / "d" / "f").write_bytes(b"12345")
        (root / "g").write_bytes(b"123")
        self.assertEqual(8, cleanup.size([root / "d", root / "g"]))


if __name__ == "__main__":
    unittest.main()
