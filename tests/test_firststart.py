"""Run from the repository root with:  python -m unittest discover tests

The start of the server installed as a Windows app package (raccontami_sync/firststart.py): where its files
go, the graphics card check and whether the setup has to run."""

import tempfile
import unittest
from pathlib import Path

from raccontami_sync import firststart

GOOD = "0, NVIDIA GeForce RTX 5080, 16303, 621.40"
SMALL = "0, NVIDIA GeForce GTX 1060, 6144, 621.40"
OLD = "0, NVIDIA GeForce RTX 3080, 10240, 552.22"


class SuggestedHomeTest(unittest.TestCase):
    def test_the_drive_with_the_most_free_space_is_suggested(self):
        self.assertEqual("F:\\raccontami", firststart.suggested_home([("C:\\", 10), ("F:\\", 900), ("D:\\", 50)]))

    def test_on_a_tie_the_first_drive_wins(self):
        self.assertEqual("C:\\raccontami", firststart.suggested_home([("C:\\", 10), ("D:\\", 10)]))

    def test_without_drives_the_user_folder_is_suggested(self):
        self.assertEqual(str(Path.home() / "raccontami"), firststart.suggested_home([]))


class ExeHomeTest(unittest.TestCase):
    """A folder the .exe installer set up: its stories, narrations and paired phones carry over."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())

    def with_data(self):
        (self.home / "server-data").mkdir()
        return self.home

    def test_the_folder_the_exe_registered_is_found(self):
        self.with_data()
        self.assertEqual(str(self.home), firststart.exe_home(lambda: str(self.home) + "\\", default=Path("Z:/none")))

    def test_a_registered_folder_without_server_data_is_not_offered(self):
        self.assertIsNone(firststart.exe_home(lambda: str(self.home), default=Path("Z:/none")))

    def test_without_a_registered_folder_the_exe_default_is_looked_at(self):
        self.with_data()
        self.assertEqual(str(self.home), firststart.exe_home(lambda: None, default=self.home))

    def test_with_no_exe_install_nothing_is_offered(self):
        self.assertIsNone(firststart.exe_home(lambda: None, default=self.home))


class RememberedTest(unittest.TestCase):
    def setUp(self):
        self.file = Path(tempfile.mkdtemp()) / "Raccontami" / "home.txt"

    def test_nothing_is_remembered_at_first(self):
        self.assertIsNone(firststart.remembered(self.file))

    def test_the_chosen_folder_is_remembered(self):
        firststart.remember(self.file, "F:\\raccontami")
        self.assertEqual("F:\\raccontami", firststart.remembered(self.file))

    def test_the_folder_is_kept_in_local_app_data(self):
        self.assertEqual(Path("X:/local/Raccontami/home.txt"), firststart.home_file({"LOCALAPPDATA": "X:/local"}))


class CardsTest(unittest.TestCase):
    def test_a_card_with_8_gb_and_a_new_driver_can_be_used(self):
        self.assertEqual("", firststart.cards(GOOD)[0].why_not)

    def test_a_card_with_6_gb_cannot(self):
        self.assertIn("needs 8", firststart.cards(SMALL)[0].why_not)

    def test_an_old_driver_cannot(self):
        self.assertIn("570 or newer", firststart.cards(OLD)[0].why_not)

    def test_one_line_per_card(self):
        self.assertEqual(2, len(firststart.cards(SMALL + "\n" + GOOD + "\n")))


class GpuProblemTest(unittest.TestCase):
    def test_a_usable_card_is_no_problem(self):
        self.assertIsNone(firststart.gpu_problem(SMALL + "\n" + GOOD))

    def test_no_driver_says_there_is_no_nvidia_card(self):
        self.assertIn("no NVIDIA graphics card", firststart.gpu_problem(None))

    def test_an_unusable_card_is_named_with_its_reason(self):
        self.assertIn("GTX 1060: 6 GB of memory", firststart.gpu_problem(SMALL))


class SetupDoneTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()

    def test_a_new_home_needs_the_setup(self):
        self.assertFalse(firststart.setup_done(self.home, ["en", "it"]))

    def test_a_finished_setup_is_not_run_again(self):
        firststart.remember(Path(self.home) / "packages" / firststart.SETUP_DONE, firststart.setup_print(["en", "it"]))
        self.assertTrue(firststart.setup_done(self.home, ["it", "en"]))

    def test_a_new_pinned_download_runs_the_setup_again(self):
        done = Path(self.home) / "packages" / firststart.SETUP_DONE
        firststart.remember(done, firststart.setup_print(["it"], pins=["ffmpeg 9.0.2"]))
        self.assertFalse(firststart.setup_done(self.home, ["it"], pins=["ffmpeg 9.1"]))

    def test_the_download_text_names_where_ffmpeg_comes_from(self):
        self.assertIn("github.com", firststart.SOURCES)

    def test_other_languages_run_the_setup_again(self):
        firststart.remember(Path(self.home) / "packages" / firststart.SETUP_DONE, firststart.setup_print(["en"]))
        self.assertFalse(firststart.setup_done(self.home, ["en", "it"]))


class DownloadTextTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()

    def test_the_first_setup_says_how_much_it_downloads(self):
        self.assertIn("35 GB", firststart.download_text(self.home))

    def test_an_update_does_not_announce_the_whole_download(self):
        firststart.remember(Path(self.home) / "packages" / firststart.SETUP_DONE, "an older setup")
        self.assertNotIn("35 GB", firststart.download_text(self.home))


if __name__ == "__main__":
    unittest.main()
