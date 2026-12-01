"""Small JPEG posters for video tiles, so a grid of clips doesn't download the clips.

A <video preload="metadata"> tile pulls far more than a frame: measured on a 12-clip grid,
48.6 MB (about 4 MB a tile) before anyone pressed play. A poster is about 20 KB. Each one is
made on first request from the frame at 0.5 s (what the tiles showed before) and kept under
storage/posters, mirroring the video's path; it's remade when the video changes. The folder is
a cache: deleting it is safe.

Public like /storage itself (an <img> can't send a bearer token), and it only ever reads
videos that /storage already serves.
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import FileResponse

from app.core.media import MediaError, media_path, run_ffmpeg, storage_root
from app.core.static_cache import IMMUTABLE, REVALIDATE, is_stamped

router = APIRouter(prefix="/posters", tags=["media"])

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
# Portrait clips 480 wide (sharp on a phone's tile), landscape 640; never upscaled.
SCALE = "scale='if(gte(iw,ih),min(640,iw),min(480,iw))':-2"
# A Hub full of new clips asks for many posters at once: make two at a time, not one ffmpeg each.
_slots = threading.BoundedSemaphore(2)
_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}
_failed: set[tuple[str, float]] = set()  # (video, mtime) ffmpeg couldn't read: don't retry each view


def poster_file(video: Path) -> Path:
    return storage_root() / "posters" / (video.relative_to(storage_root()).as_posix() + ".jpg")


def _video(path: str) -> Path:
    """The local video a "storage/..." path names, or 404."""
    if not path.startswith("storage/") or Path(path).suffix.lower() not in VIDEO_EXTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not a video.")
    root = storage_root()
    video = media_path(path).resolve()
    # Only files /storage serves, and never a poster of a poster. (S3-only videos aren't fetched
    # just for a thumbnail: the tile falls back to the video itself.)
    if not video.is_relative_to(root) or video.is_relative_to(root / "posters") or not video.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Video not found.")
    return video


def _make(video: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part.jpg")
    for at in ("0.5", "0"):  # clips shorter than half a second have no frame at 0.5
        try:
            run_ffmpeg(["-ss", at, "-i", str(video), "-frames:v", "1", "-vf", SCALE, "-q:v", "5", str(tmp)], timeout=60)
        except MediaError:
            continue
        if tmp.is_file() and tmp.stat().st_size:
            os.replace(tmp, dst)
            return
    tmp.unlink(missing_ok=True)
    raise MediaError("No frame to show.")


def ensure_poster(video: Path) -> Path:
    dst = poster_file(video)
    mtime = video.stat().st_mtime
    if dst.is_file() and dst.stat().st_mtime >= mtime:
        return dst
    key = str(video)
    with _guard:
        if (key, mtime) in _failed:
            raise MediaError("No frame to show.")
        lock = _locks.setdefault(key, threading.Lock())
    with lock:  # a second request for the same poster waits for the first instead of re-making it
        if not (dst.is_file() and dst.stat().st_mtime >= mtime):
            with _slots:
                try:
                    _make(video, dst)
                except MediaError:
                    with _guard:
                        _failed.add((key, mtime))
                    raise
    with _guard:
        _locks.pop(key, None)
    return dst


@router.get("/{path:path}")
def poster(path: str, request: Request) -> Response:
    """A poster for /storage/<path> (a video). 404 if there isn't one: the tile shows the video."""
    video = _video(path)
    try:
        dst = ensure_poster(video)
    except MediaError as err:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(err)) from err
    # Same rule as /storage: a timestamped file is never rewritten, so its poster can be kept.
    cache = IMMUTABLE if is_stamped(video.name) else REVALIDATE
    response = FileResponse(dst, media_type="image/jpeg", stat_result=dst.stat(), headers={"Cache-Control": cache})
    etag = response.headers.get("etag")
    if etag and etag in re.split(r"\s*,\s*", request.headers.get("if-none-match", "")):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag, "Cache-Control": cache})
    return response
