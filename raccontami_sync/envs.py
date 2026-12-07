"""How each Python environment of the server runs, in one place.

Installed with the .exe (or by hand), an environment is a venv with its own python.exe:
  <home>/env (the server), <tts>/env-a (VoxCPM2), <tts>/env-c (Qwen3-TTS).

Installed as a Windows app package, a venv cannot work: its python.exe is outside the package, so Windows
starts it outside the package, where the package's own Python may not be started (and a package update
moves that Python, which a venv remembers by its path). There an environment is a plain folder of packages
(pip install --target), always run by the package's own Python with that folder on PYTHONPATH:
  <home>/packages/server, <home>/packages/env-a, <home>/packages/env-c
(names the .exe's uninstaller does not delete, so both kinds can share one home folder).

Only the standard library here: the first start uses it before any package is installed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SERVER = "server"
PACKAGES = "packages"  # <home>/packages/<name>: the package build's environments
STAMP = ".raccontami-packages"  # written in an environment once its packages are in, with what they came from
APPMODEL_ERROR_NO_PACKAGE = 15700


def package_name() -> str | None:
    """The full name of the Windows app package this process runs in, or None (not Windows, or not packaged)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.windll.kernel32
    n = wintypes.UINT(0)
    if k32.GetCurrentPackageFullName(ctypes.byref(n), None) == APPMODEL_ERROR_NO_PACKAGE:
        return None
    buf = ctypes.create_unicode_buffer(max(n.value, 1))
    if k32.GetCurrentPackageFullName(ctypes.byref(n), buf) != 0:
        return None
    return buf.value or None


def packaged(name=package_name) -> bool:
    return name() is not None


def voices_root(home: Path, tts: Path, is_packaged: bool) -> Path:
    """The folder that holds the voice environments, each in a folder named after it (env-a, env-c)."""
    return Path(home) / PACKAGES if is_packaged else Path(tts)


def folder(home: Path, tts: Path, env: str, is_packaged: bool) -> Path:
    """Where environment [env] ("server", "env-a", "env-c") lives."""
    if env == SERVER and not is_packaged:
        return Path(home) / "env"
    return voices_root(home, tts, is_packaged) / env


def python(home: Path, tts: Path, env: str, is_packaged: bool) -> str:
    """The python.exe that runs [env]: the venv's own, or the package's (the one running now)."""
    if is_packaged:
        return str(Path(sys.executable).with_name("python.exe" if os.name == "nt" else Path(sys.executable).name))
    f = folder(home, tts, env, False)
    return str(f / "Scripts" / "python.exe" if os.name == "nt" else f / "bin" / "python")


def installed(home: Path, tts: Path, env: str, is_packaged: bool) -> bool:
    """Whether [env] is there: a venv's python.exe, or a package folder whose packages are all in (its stamp)."""
    if is_packaged:
        return (folder(home, tts, env, True) / STAMP).is_file()
    return Path(python(home, tts, env, False)).exists()


def environ(base, home: Path, tts: Path, env: str, is_packaged: bool, code: Path | None = None) -> dict:
    """The variables a program of [env] runs with. A package folder replaces PYTHONPATH (a voice must not see
    the server's packages, which it would inherit), with [code] (the server's own modules) first when given.
    Triton finds its bundled C compiler through Python's own site-packages, which is not this folder, so CC
    points at it (without, it tries any gcc on PATH, which fails)."""
    out = dict(base)
    if not is_packaged:
        return out
    f = folder(home, tts, env, True)
    out["PYTHONPATH"] = os.pathsep.join(([str(code)] if code else []) + [str(f)])
    tcc = f / "triton" / "runtime" / "tcc" / "tcc.exe"
    if tcc.is_file():
        out["CC"] = str(tcc)
    return out
