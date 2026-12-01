"""Tile posters: a small JPEG per video instead of the browser pulling megabytes of each clip,
and the lean clip list the Hub polls."""
from __future__ import annotations

import os
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api import clips as clips_api
from app.api import posters
from app.api.deps import get_owner
from app.config import settings
from app.core.media import run_ffmpeg
from app.db import Base, get_db
from app.models.clip import Clip
from app.models.enums import CaptionMode, ClipStatus
from app.models.user import User


@pytest.fixture
def storage(monkeypatch, tmp_path):
    root = tmp_path / "storage"
    monkeypatch.setattr(settings, "storage_dir", str(root))
    (root / "clips").mkdir(parents=True)
    posters._failed.clear()
    return root


@pytest.fixture
def client():
    test_app = FastAPI()
    test_app.include_router(posters.router, prefix="/api")
    return TestClient(test_app)


def _video(path, seconds=1.5, size="1080x1920"):
    run_ffmpeg(["-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:duration={seconds}", "-pix_fmt", "yuv420p", str(path)], timeout=60)
    return path


def test_poster_is_a_small_jpeg_made_once_and_revalidated(storage, client):
    _video(storage / "clips" / "clip_1.mp4")

    res = client.get("/api/posters/storage/clips/clip_1.mp4")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    assert res.content[:2] == b"\xff\xd8"
    assert len(res.content) < 80_000  # vs megabytes for a <video> tile
    assert res.headers["cache-control"] == "public, no-cache"  # name not stamped: may be rewritten
    cached = storage / "posters" / "clips" / "clip_1.mp4.jpg"
    assert cached.is_file()

    made = cached.stat().st_mtime
    again = client.get("/api/posters/storage/clips/clip_1.mp4", headers={"If-None-Match": res.headers["etag"]})
    assert again.status_code == 304 and not again.content
    assert cached.stat().st_mtime == made  # not re-made


def test_poster_is_remade_when_the_video_changes(storage, client):
    video = _video(storage / "clips" / "clip_2.mp4")
    first = client.get("/api/posters/storage/clips/clip_2.mp4")
    cached = storage / "posters" / "clips" / "clip_2.mp4.jpg"
    old = time.time() - 60
    os.utime(cached, (old, old))  # the video is now newer than its poster
    _video(video, size="720x1280")

    second = client.get("/api/posters/storage/clips/clip_2.mp4")
    assert second.status_code == 200
    assert second.headers["etag"] != first.headers["etag"]


def test_stamped_videos_get_posters_cached_for_good(storage, client):
    _video(storage / "clips" / "clip_3_s1_1792809602.mp4")
    res = client.get("/api/posters/storage/clips/clip_3_s1_1792809602.mp4")
    assert res.status_code == 200
    assert "immutable" in res.headers["cache-control"]


@pytest.mark.parametrize(
    "path",
    [
        "storage/clips/missing.mp4",
        "storage/clips/notes.txt",
        "storage/../secret.mp4",
        "clips/clip_1.mp4",  # not a /storage path
        "storage/posters/clips/clip_1.mp4.jpg",
    ],
)
def test_only_videos_storage_serves_get_posters(storage, client, path):
    _video(storage / "clips" / "clip_1.mp4")
    (storage / "clips" / "notes.txt").write_text("hi")
    (storage.parent / "secret.mp4").write_bytes(b"x")
    assert client.get(f"/api/posters/{path}").status_code == 404


def test_unreadable_video_is_a_404_so_the_tile_shows_the_video(storage, client):
    (storage / "clips" / "broken.mp4").write_bytes(b"not a video")
    assert client.get("/api/posters/storage/clips/broken.mp4").status_code == 404
    assert not (storage / "posters" / "clips" / "broken.mp4.jpg").exists()
    assert client.get("/api/posters/storage/clips/broken.mp4").status_code == 404  # remembered, not retried


def test_clip_list_can_leave_out_transcripts():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    user = User(email="lean@test.local", password_hash="mock")
    db.add(user)
    db.commit()
    words = [{"word": "Hello", "start": 0.0, "end": 0.5}]
    db.add(Clip(user_id=user.id, start_s=0, end_s=1, title="A", status=ClipStatus.READY,
                caption_mode=CaptionMode.PLATFORM_NATIVE, transcript_json=words))
    db.commit()

    test_app = FastAPI()
    test_app.include_router(clips_api.router, prefix="/api")
    test_app.dependency_overrides[get_owner] = lambda: user
    test_app.dependency_overrides[get_db] = lambda: db
    api = TestClient(test_app)

    assert [w["word"] for w in api.get("/api/clips").json()[0]["transcript_json"]] == ["Hello"]  # unchanged by default
    lean = api.get("/api/clips?transcripts=false").json()[0]
    assert lean["transcript_json"] is None and lean["title"] == "A"
    db.close()
