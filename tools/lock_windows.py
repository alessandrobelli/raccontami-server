"""Writes the Windows lock files: every package of each environment at one version, with the hash of the
one file the Windows installer downloads for it, so every install gets the same bytes (pip --require-hashes).

  requirements-torch-lock-windows.txt    torch and torchaudio with CUDA (the installer's PyTorch step, --no-deps)
  requirements-lock-windows.txt          the rest of the server's environment (requirements.txt)
  requirements-voxcpm-lock-windows.txt   the rest of VoxCPM2's (requirements-voxcpm.txt)
  requirements-qwen-lock-windows.txt     the rest of Qwen3-TTS's (requirements-qwen.txt)

What PyTorch needs (sympy, fsspec...) is in each environment's lock, not PyTorch's: the environments need
different versions of some (VoxCPM2's datasets wants an older fsspec).

The requirements*.txt stay the files people edit, and what Linux and Docker install. After changing one,
run this again on Windows with Python 3.12 (the installer's): it only resolves, nothing is installed, but
pip downloads what it cannot read the requirements of without the file, PyTorch's 2.8 GB among them
(kept in pip's cache for the next run).

  python tools/lock_windows.py                 the locked versions stay; only what changed is resolved
  python tools/lock_windows.py --newest        the newest versions the requirements allow
  python tools/lock_windows.py --from-env server=F:/raccontami/env voxcpm=F:/raccontami/tts/env-a qwen=F:/raccontami/tts/env-c

--from-env takes the versions of environments known to work instead of the lock's. When a changed
requirement no longer allows a locked version, pip says so: run with --newest, or change the requirement.

Packages that come only as source (openai-whisper, docopt) are built on the user's computer: their own
file is checked, the tools pip builds them with are not.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
_spec = importlib.util.spec_from_file_location("install_steps", REPO / "install" / "install.py")
_install = importlib.util.module_from_spec(_spec)
sys.modules["install_steps"] = _install  # its dataclasses look their module up there
_spec.loader.exec_module(_install)
# the installer's PyTorch and the names it reads the locks under: one place
TORCH, TORCH_INDEX, TORCH_LOCK, lock_name = _install.TORCH, _install.TORCH_INDEX, _install.TORCH_LOCK, _install.lock_name

PYPI = "https://pypi.org/simple"
ENVS = {"server": "requirements.txt", "voxcpm": "requirements-voxcpm.txt", "qwen": "requirements-qwen.txt"}
TORCH_NAMES = {"torch", "torchaudio"}


def canonical(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def torch_pins() -> list[str]:
    """torch==2.11.0 -> torch==2.11.0+cu128: the CUDA build, as the PyTorch index names it"""
    tag = TORCH_INDEX.rstrip("/").rsplit("/", 1)[-1]
    return [f"{p}+{tag}" for p in TORCH]


def frozen(env: str) -> list[str]:
    """What a working environment has: name==version lines (local folders and links left out)."""
    py = Path(env) / "Scripts" / "python.exe"
    out = subprocess.run([str(py), "-m", "pip", "freeze", "--all"], capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if "==" in line and "@" not in line and not line.startswith("-")]


def resolve(requirements: list[str], constraints: list[str], folder: Path, name: str) -> list[dict]:
    """What pip would install for these, read from its report (pip install --dry-run)."""
    cons = folder / f"{name}-constraints.txt"
    cons.write_text("\n".join(constraints) + "\n", encoding="utf-8")
    report = folder / f"{name}-report.json"
    subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet",
                    "--disable-pip-version-check", "--report", str(report), "--index-url", TORCH_INDEX,
                    "--extra-index-url", PYPI, "-c", str(cons), *requirements], check=True)
    return json.loads(report.read_text(encoding="utf-8"))["install"]


def sha256(item: dict) -> str:
    info = item["download_info"].get("archive_info", {})
    digest = info.get("hashes", {}).get("sha256") or info.get("hash", "").partition("sha256=")[2]
    if not digest:
        raise SystemExit(f"no sha256 for {item['metadata']['name']} ({item['download_info']['url']})")
    return digest


def pypi_sha256(name: str, version: str, filename: str) -> str:
    """The same file's hash on PyPI, for a package the resolver took from the PyTorch index's copy:
    the packages steps install from PyPI only."""
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as r:
        for f in json.load(r)["urls"]:
            if f["filename"] == filename:
                return f["digests"]["sha256"]
    raise SystemExit(f"{filename} is not on PyPI: {name} {version} cannot be in a packages lock")


def lines(items: list[dict], from_pypi: bool) -> list[str]:
    out = []
    for item in sorted(items, key=lambda i: canonical(i["metadata"]["name"])):
        name, version, url = item["metadata"]["name"], item["metadata"]["version"], item["download_info"]["url"]
        digest = sha256(item)
        if from_pypi and "files.pythonhosted.org" not in url:
            digest = pypi_sha256(name, version, url.rsplit("/", 1)[-1].split("#")[0])
        source = "" if url.endswith(".whl") else "  # source only: built on the computer"
        out.append(f"{name}=={version} \\\n    --hash=sha256:{digest}{source}")
    return out


def locked(path: Path) -> list[str]:
    """The name==version lines of a lock written before: kept unless --newest, so running this after
    adding a package changes only what that package brings."""
    if not path.exists():
        return []
    return [line.split()[0] for line in path.read_text(encoding="utf-8").splitlines()
            if "==" in line and not line.startswith("#")]


def write(path: Path, origin: str, body: list[str]) -> None:
    head = [f"# {origin}, locked for Windows and Python 3.12 by tools/lock_windows.py: do not edit, run it again.",
            "# The installer installs it with pip --require-hashes."]
    path.write_text("\n".join(head + body) + "\n", encoding="utf-8")
    print(f"wrote {path.name}: {len(body)} packages")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from-env", nargs="*", default=[], metavar="NAME=FOLDER",
                    help="keep the versions of a working environment (server, voxcpm, qwen) instead of the lock's")
    ap.add_argument("--newest", action="store_true", help="take the newest versions the requirements allow")
    args = ap.parse_args(argv)
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
        raise SystemExit("run this on Windows with Python 3.12, the installer's: the locks name its files")
    envs = dict(e.split("=", 1) for e in args.from_env)
    if set(envs) - set(ENVS):
        raise SystemExit(f"--from-env takes {', '.join(ENVS)}")
    keep = {} if args.newest else {name: locked(REPO / lock_name(req)) for name, req in ENVS.items()}
    keep.update({name: frozen(folder) for name, folder in envs.items()})

    folder = Path(tempfile.mkdtemp(prefix="raccontami-lock-"))
    for name, requirements in ENVS.items():
        items = resolve(["-r", str(REPO / requirements), *torch_pins()], keep.get(name, []), folder, name)
        torch = [i for i in items if canonical(i["metadata"]["name"]) in TORCH_NAMES]
        rest = [i for i in items if canonical(i["metadata"]["name"]) not in TORCH_NAMES]
        if name == "server":  # the same two files in every environment
            write(REPO / TORCH_LOCK, f"PyTorch {' '.join(torch_pins())} from {TORCH_INDEX}, without what it needs "
                  "(each environment's lock has that)", lines(torch, from_pypi=False))
        write(REPO / lock_name(requirements), f"{requirements} without PyTorch itself ({TORCH_LOCK})",
              lines(rest, from_pypi=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
