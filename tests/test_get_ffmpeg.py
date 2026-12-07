import hashlib
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("get_ffmpeg", ROOT / "tools" / "get_ffmpeg.py")
get_ffmpeg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(get_ffmpeg)

MEMBER = "ffmpeg-9.0.2-essentials_build/bin/ffmpeg.exe"


def archive(content=b"the program") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(MEMBER, content)
        z.writestr("ffmpeg-9.0.2-essentials_build/bin/ffplay.exe", b"not wanted")
    return buf.getvalue()


def opener(data: bytes):
    return lambda url, timeout=None: io.BytesIO(data)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.dest = Path(tempfile.mkdtemp()) / "ffmpeg"

    def fetch(self, data, sha=None):
        sha = sha or hashlib.sha256(data).hexdigest()
        get_ffmpeg.fetch("https://example.invalid/f.zip", sha, MEMBER, self.dest, opener=opener(data), out=io.StringIO())

    def test_the_program_is_unpacked_into_the_folder(self):
        self.fetch(archive())
        self.assertEqual(b"the program", (self.dest / "ffmpeg.exe").read_bytes())

    def test_only_the_program_is_kept(self):
        self.fetch(archive())
        self.assertEqual(["ffmpeg.exe"], sorted(p.name for p in self.dest.iterdir()))

    def test_a_download_with_another_hash_is_refused(self):
        with self.assertRaises(SystemExit):
            self.fetch(archive(), sha="0" * 64)

    def test_a_refused_download_leaves_nothing(self):
        with self.assertRaises(SystemExit):
            self.fetch(archive(), sha="0" * 64)
        self.assertEqual([], list(self.dest.parent.iterdir()))

    def test_a_newer_copy_replaces_the_old_one(self):
        self.fetch(archive(b"old"))
        self.fetch(archive(b"new"))
        self.assertEqual(b"new", (self.dest / "ffmpeg.exe").read_bytes())

    def test_progress_is_written_the_way_the_setup_window_reads_it(self):
        out = io.StringIO()
        data = archive()
        get_ffmpeg.fetch("u", hashlib.sha256(data).hexdigest(), MEMBER, self.dest, opener=opener(data), out=out)
        self.assertIn(f"Progress {len(data)} of {len(data)}", out.getvalue())


if __name__ == "__main__":
    unittest.main()
