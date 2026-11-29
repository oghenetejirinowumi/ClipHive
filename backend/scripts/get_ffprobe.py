"""Fetch ffprobe for editor exports on Windows: python scripts/get_ffprobe.py (from backend/).

The API bundles ffmpeg (imageio-ffmpeg) but not ffprobe, which the HyperFrames renderer needs to
read media before an export. This downloads the official gyan.dev "essentials" build, checks its
published SHA-256, and keeps only ffprobe.exe in backend/bin/ (gitignored), where the API finds
it whatever folder it runs from. About 120 MB to download, 0.2 GB of disk; the zip is deleted.

Linux servers don't need this: `apt install ffmpeg` ships ffprobe (deploy/oracle/setup.sh does it).
macOS: `brew install ffmpeg`.
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
BIN_DIR = Path(__file__).resolve().parents[1] / "bin"


def main() -> int:
    target = BIN_DIR / "ffprobe.exe"
    if os.name != "nt":
        print("Not Windows: install FFmpeg with your package manager (it includes ffprobe).")
        return 1
    if target.is_file():
        print(f"Already there: {target}")
        return 0
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    expected = urllib.request.urlopen(ZIP_URL + ".sha256", timeout=60).read().decode().split()[0].lower()
    # Download next to the target (not %TEMP%), so a nearly full system drive isn't touched.
    with tempfile.TemporaryDirectory(dir=BIN_DIR) as tmp:
        archive = Path(tmp) / "ffmpeg.zip"
        print(f"Downloading {ZIP_URL} ...")
        digest = hashlib.sha256()
        with urllib.request.urlopen(ZIP_URL, timeout=120) as resp, archive.open("wb") as out:
            while chunk := resp.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            print("Checksum mismatch; nothing installed. Try again later.")
            return 1
        with zipfile.ZipFile(archive) as zf:
            member = next((n for n in zf.namelist() if n.endswith("/bin/ffprobe.exe")), None)
            if member is None:
                print("ffprobe.exe isn't in that archive; nothing installed.")
                return 1
            target.write_bytes(zf.read(member))
    print(f"Installed {target}. Editor exports will use it from the next export on.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
