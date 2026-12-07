"""Downloads ffmpeg, the audio tool the server decodes and encodes with, at a fixed version checked by its
SHA-256, and keeps only ffmpeg.exe. Used by the setup of a Windows app package (install/install.py), which
brings no ffmpeg of its own; the .exe installer downloads the same version itself.

  python tools/get_ffmpeg.py URL SHA256 MEMBER FOLDER

MEMBER is the program's path inside the zip; FOLDER gets ffmpeg.exe. A download with another hash is
refused and leaves nothing behind.
"""

import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

CHUNK = 1 << 20


def fetch(url: str, sha256: str, member: str, dest: Path, opener=urllib.request.urlopen, out=sys.stdout) -> None:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".ffmpeg-", dir=dest.parent))  # beside dest: the swap below stays on one drive
    try:
        archive = work / "ffmpeg.zip"
        digest = hashlib.sha256()
        done = 0
        with opener(url, timeout=60) as r, open(archive, "wb") as f:
            total = int(getattr(r, "headers", {}).get("Content-Length") or 0)
            while chunk := r.read(CHUNK):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if total:
                    print(f"Progress {done} of {total}", file=out, flush=True)  # the setup window's bar (console95.py)
        if not total:
            print(f"Progress {done} of {done}", file=out, flush=True)
        if digest.hexdigest() != sha256.lower():
            sys.exit(f"ffmpeg: the download has SHA-256 {digest.hexdigest()}, expected {sha256}")
        fresh = work / "bin"
        fresh.mkdir()
        with zipfile.ZipFile(archive) as z, z.open(member) as src, open(fresh / "ffmpeg.exe", "wb") as exe:
            shutil.copyfileobj(src, exe)
        if dest.exists():
            shutil.rmtree(dest)
        fresh.replace(dest)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    fetch(sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4]))
    print("ffmpeg ready")
