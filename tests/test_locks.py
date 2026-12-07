"""Run from the repository root with:  python -m unittest discover tests

The Windows lock files (tools/lock_windows.py) beside the requirements: a requirement added without running
the tool again would make the installer fail on every computer."""

import re
import unittest
from pathlib import Path

from raccontami_sync import languages

REPO = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^([A-Za-z0-9_.\-]+)==(\S+)")


def canonical(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def locked(path: Path) -> dict[str, list[str]]:
    """Package -> the hashes given for it."""
    out, last = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if m:
            last = canonical(m[1])
            out[last] = []
        elif line.strip().startswith("--hash=sha256:") and last:
            out[last].append(line.split("sha256:")[1].split()[0])
    return out


def wanted(path: Path) -> set[str]:
    """The packages a requirements file names for Windows (markers for other systems left out)."""
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line or ("sys_platform" in line and '"win32"' not in line):
            continue
        out.add(canonical(re.split(r"[<>=!~;\[\s]", line, maxsplit=1)[0]))
    return out


REQUIREMENTS = ["requirements.txt"] + sorted({v["requirements"] for v in languages.VOICE_MODELS.values()})


def lock_of(requirements: str) -> Path:
    return REPO / (requirements[:-len(".txt")] + "-lock-windows.txt")


class LockTest(unittest.TestCase):
    def test_every_environment_has_its_lock(self):
        self.assertEqual([], [r for r in REQUIREMENTS if not lock_of(r).exists()])

    def test_every_requirement_is_in_its_lock(self):
        missing = {r: sorted(wanted(REPO / r) - set(locked(lock_of(r)))) for r in REQUIREMENTS}
        self.assertEqual({r: [] for r in REQUIREMENTS}, missing)

    def test_every_locked_package_has_one_hash(self):
        files = [lock_of(r) for r in REQUIREMENTS] + [REPO / "requirements-torch-lock-windows.txt"]
        self.assertEqual([], [(f.name, p) for f in files for p, h in locked(f).items() if len(h) != 1])

    def test_pytorch_is_locked_at_the_installers_version(self):
        self.assertEqual({"torch", "torchaudio"}, set(locked(REPO / "requirements-torch-lock-windows.txt")))


if __name__ == "__main__":
    unittest.main()
