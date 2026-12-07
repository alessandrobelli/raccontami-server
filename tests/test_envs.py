"""Run from the repository root with:  python -m unittest discover tests

How each Python environment runs (raccontami_sync/envs.py): a venv, or a package folder run by the
Windows app package's own Python."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from raccontami_sync import envs

HOME = Path("C:/home")
TTS = HOME / "tts"


class PackagedTest(unittest.TestCase):
    def test_a_package_name_means_packaged(self):
        self.assertTrue(envs.packaged(lambda: "Raccontami_1.0.0.0_x64__abc"))

    def test_no_package_name_means_not_packaged(self):
        self.assertFalse(envs.packaged(lambda: None))

    def test_this_test_run_is_not_packaged(self):
        self.assertIsNone(envs.package_name())


class FolderTest(unittest.TestCase):
    def test_the_venv_server_is_home_env(self):
        self.assertEqual(HOME / "env", envs.folder(HOME, TTS, "server", False))

    def test_a_venv_voice_is_under_tts(self):
        self.assertEqual(TTS / "env-a", envs.folder(HOME, TTS, "env-a", False))

    def test_a_packaged_voice_is_under_packages(self):
        self.assertEqual(HOME / "packages" / "env-a", envs.folder(HOME, TTS, "env-a", True))

    def test_the_packaged_server_is_under_packages(self):
        self.assertEqual(HOME / "packages" / "server", envs.folder(HOME, TTS, "server", True))


class PythonTest(unittest.TestCase):
    def test_a_packaged_environment_runs_the_python_running_now(self):
        self.assertEqual(Path(sys.executable).parent, Path(envs.python(HOME, TTS, "env-a", True)).parent)

    @unittest.skipUnless(os.name == "nt", "Windows layout")
    def test_a_venv_runs_its_own_python(self):
        self.assertEqual(str(TTS / "env-c" / "Scripts" / "python.exe"), envs.python(HOME, TTS, "env-c", False))


class InstalledTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.tts = self.home / "tts"

    def test_a_package_folder_without_its_stamp_is_not_installed(self):
        (self.home / "packages" / "env-a").mkdir(parents=True)
        self.assertFalse(envs.installed(self.home, self.tts, "env-a", True))

    def test_a_package_folder_with_its_stamp_is_installed(self):
        f = self.home / "packages" / "env-a"
        f.mkdir(parents=True)
        (f / envs.STAMP).write_text("x", encoding="utf-8")
        self.assertTrue(envs.installed(self.home, self.tts, "env-a", True))

    def test_a_venv_without_python_is_not_installed(self):
        (self.tts / "env-a").mkdir(parents=True)
        self.assertFalse(envs.installed(self.home, self.tts, "env-a", False))


class EnvironTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.tts = self.home / "tts"

    def test_a_venv_changes_nothing(self):
        self.assertEqual({"PYTHONPATH": "x"}, envs.environ({"PYTHONPATH": "x"}, self.home, self.tts, "env-a", False))

    def test_a_package_folder_replaces_the_inherited_pythonpath(self):
        env = envs.environ({"PYTHONPATH": "server-packages"}, self.home, self.tts, "env-a", True)
        self.assertEqual(str(self.home / "packages" / "env-a"), env["PYTHONPATH"])

    def test_the_code_comes_before_the_packages(self):
        env = envs.environ({}, self.home, self.tts, "server", True, code=Path("C:/app"))
        self.assertEqual(os.pathsep.join([str(Path("C:/app")), str(self.home / "packages" / "server")]), env["PYTHONPATH"])

    def test_triton_gets_its_own_compiler(self):
        tcc = self.home / "packages" / "env-a" / "triton" / "runtime" / "tcc" / "tcc.exe"
        tcc.parent.mkdir(parents=True)
        tcc.write_bytes(b"")
        self.assertEqual(str(tcc), envs.environ({}, self.home, self.tts, "env-a", True)["CC"])

    def test_no_triton_sets_no_compiler(self):
        self.assertNotIn("CC", envs.environ({}, self.home, self.tts, "server", True))


if __name__ == "__main__":
    unittest.main()
