"""A reused project id must never inherit an older project's files (SQLite reuses deleted ids)."""
from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

from app.services.ingest import pipeline


def test_drop_stale_files_keeps_only_this_jobs_files(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "job_dir", lambda job_id: tmp_path)
    old = tmp_path / "analysis.json"  # an older project's cached moments
    old.write_text("{}")
    week_ago = time.time() - 7 * 86400
    os.utime(old, (week_ago, week_ago))
    (tmp_path / "sections").mkdir()
    old_section = tmp_path / "sections" / "moment_1_2.mp4"
    old_section.write_bytes(b"x")
    os.utime(old_section, (week_ago, week_ago))
    mine = tmp_path / "audio.mp4.part"  # this job's partial download: must survive to resume
    mine.write_bytes(b"y")

    created = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1)  # naive UTC, as SQLite stores it
    pipeline.drop_stale_files(1, created)

    assert not old.exists() and not old_section.exists()
    assert mine.exists()
    assert pipeline.belongs_to_job(mine, created)


def test_drop_stale_files_without_a_folder_or_date_is_a_no_op(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "job_dir", lambda job_id: tmp_path / "missing")
    pipeline.drop_stale_files(1, datetime.now(UTC))
    pipeline.drop_stale_files(1, None)
