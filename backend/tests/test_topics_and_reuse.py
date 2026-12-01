"""Topic candidates (a model reading the transcript, loud or not) and a deleted project's worker
never touching the new project that reuses its id. Fake model, in-memory SQLite, no network."""
from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import app.models  # noqa: F401
import pytest
from app.db import Base
from app.models import ImportJob, ImportSource, ImportStatus, User
from app.schemas.clip import TranscriptWord
from app.services.agents import runtime
from app.services.agents.producer import _found_text
from app.services.clip import topics
from app.services.ingest import pipeline
from app.services.ingest.downloader import Cancelled
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


def _words(duration: int) -> list[TranscriptWord]:
    return [TranscriptWord(word=f"w{t}", start=float(t), end=t + 0.5) for t in range(0, duration, 2)]


def _fake_client(reply: str):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), calls


def test_topic_candidates_read_what_is_said(monkeypatch):
    reply = "Here you go:\n" + json.dumps({"moments": [
        {"start_s": 100, "end_s": 250, "score": 88, "why": "controversial take on fame"},
        {"start_s": 120, "end_s": 260, "score": 60, "why": "overlaps the first"},
        {"start_s": 900, "end_s": 900, "score": 75, "why": "story about the broken arm"},  # a point in time
        {"start_s": "x", "end_s": 10},  # unreadable: skipped
    ]})
    client, calls = _fake_client(reply)
    monkeypatch.setattr(runtime, "agent_client", lambda provider=None: (client, "m", "openai:m"))

    found = topics.topic_candidates(_words(1200), 1200.0, 5, "120-180s", 150, exclude=[(880.0, 1000.0)])

    assert len(calls) == 1 and "120-180s" in calls[0]["messages"][0]["content"]
    assert "[90s] w90" in calls[0]["messages"][1]["content"]  # 30-second lines, stamped in seconds
    # The overlapping weaker one and the excluded one are dropped; the reason says it was found by topic.
    assert [(h.start_s, h.end_s) for h in found] == [(100.0, 250.0)]
    assert found[0].reason == topics.TOPIC_PREFIX + "controversial take on fame"


def test_topic_point_in_time_gets_a_window_and_long_videos_are_read_in_parts(monkeypatch):
    client, calls = _fake_client(json.dumps({"moments": [{"start_s": 500, "score": 70, "why": "a hot take"}]}))
    monkeypatch.setattr(runtime, "agent_client", lambda provider=None: (client, "m", "openai:m"))

    found = topics.topic_candidates(_words(4 * 3600), 4 * 3600.0, 5, "15-60s", 30)

    assert len(calls) == 3  # 4 hours in parts of up to 90 minutes
    assert (found[0].start_s, found[0].end_s) == (500.0, 530.0)


def test_topic_candidates_need_a_model_and_never_raise(monkeypatch):
    monkeypatch.setattr(runtime, "agent_client", lambda provider=None: (None, None, None))
    assert topics.topic_candidates(_words(600), 600.0, 3, "15-60s", 30) == []

    def boom(**kwargs):
        raise RuntimeError("rate limited")

    broken = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=boom)))
    monkeypatch.setattr(runtime, "agent_client", lambda provider=None: (broken, "m", "openai:m"))
    assert topics.topic_candidates(_words(600), 600.0, 3, "15-60s", 30) == []


def test_found_text_counts_topics():
    cands = [{"found_by": "topic"}] * 2 + [{"found_by": "loudness"}] * 3 + [{"found_by": "speech"}]
    assert _found_text(cands) == "Found 2 by topic, 3 loud moments and 1 by what's said to review"
    assert _found_text([{"found_by": "loudness"}] * 4) == "Found 4 loud moments to review"


@pytest.fixture
def Session(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(pipeline, "SessionLocal", factory)
    with factory() as db:
        db.add(User(id=1, email="demo@example.com", password_hash="x"))
        db.commit()
    yield factory
    engine.dispose()


def _job(db, created: datetime) -> None:
    db.add(ImportJob(id=1, user_id=1, source=ImportSource.YOUTUBE, url="https://youtu.be/x", clip_count=3, clip_seconds=0,
                     status=ImportStatus.ANALYZING, created_at=created))
    db.commit()


def test_a_deleted_projects_worker_stops_and_leaves_the_new_project_with_its_id_alone(Session):
    old = datetime(2026, 12, 1, 11, 33, tzinfo=UTC)
    with Session() as db:
        _job(db, old)
    event = threading.Event()
    pipeline._local.job = (1, old.replace(tzinfo=None), event)  # this thread runs the old project 1
    try:
        pipeline._check(1)  # still ours: no error
        with Session() as db:  # the project is deleted and a new one gets id 1
            db.delete(db.get(ImportJob, 1))
            db.commit()
            _job(db, old + timedelta(minutes=14))
        assert pipeline._stopped(1)
        with pytest.raises(Cancelled):
            pipeline._check(1)
        pipeline._update(1, detail="Cutting clip 1")
        pipeline._fail(1, "Cancelled.")
        with Session() as db:
            new = db.get(ImportJob, 1)
            assert new.detail is None and new.status == ImportStatus.ANALYZING  # untouched
    finally:
        pipeline._local.job = None
