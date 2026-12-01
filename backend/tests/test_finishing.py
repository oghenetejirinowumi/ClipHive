"""Clip length rules, whole-moment cuts, hooks, swear masking and finishing (captions + hook + sound)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api import clips as clips_api
from app.api import inbox as inbox_api
from app.api.deps import get_owner
from app.config import settings
from app.core.media import run_ffmpeg
from app.db import Base, get_db
from app.models.caption_style import CaptionStyle
from app.models.clip import Clip
from app.models.enums import CaptionMode, ClipStatus
from app.models.user import User
from app.schemas.clip import TranscriptWord
from app.services.agents import producer, publisher
from app.services.ai import hooks
from app.services.caption.ass_generator import ASSGenerator, StyleSpec
from app.services.caption.burner import burn_subtitles
from app.services.caption.censor import censor_text, censor_words, has_swearing
from app.services.clip import finish
from app.services.clip.lengths import length_rule
from app.services.clip.moments import complete_moment


# ---------- lengths ----------
def test_length_rules():
    auto = length_rule(0)
    assert auto.auto and (auto.min_s, auto.max_s) == (15, 60)
    assert (length_rule(30).min_s, length_rule(30).max_s) == (10, 30)  # "Up to 30s"
    assert (length_rule(60).min_s, length_rule(60).max_s) == (30, 60)  # "30s-1min"
    assert length_rule(None).auto and length_rule(5).max_s == 10  # nonsense values are clamped


# ---------- whole moments ----------
def _talk(*stretches: tuple[float, float]) -> list[TranscriptWord]:
    """Words every 0.4 s through each (start, end) stretch of talk."""
    words = []
    for a, b in stretches:
        t = a
        while t < b:
            words.append(TranscriptWord(word="w", start=round(t, 2), end=round(t + 0.35, 2)))
            t += 0.4
    return words


def test_complete_moment_takes_the_setup_and_finishes_the_stretch():
    words = _talk((100, 118), (125, 140))  # a story, a pause, then something else
    start, end = complete_moment(105, 115, words, min_len=15, max_len=60)
    assert start <= 100 and 117.5 <= end <= 120  # from where the story starts until it (and the reaction) ends
    assert end < 125  # doesn't run into the next exchange


def test_complete_moment_never_exceeds_the_maximum():
    words = _talk((0, 200))  # nonstop talk
    start, end = complete_moment(100, 110, words, min_len=15, max_len=30)
    assert end - start <= 30


def test_complete_moment_takes_in_the_next_stretch_when_too_short():
    words = _talk((50, 54), (56, 66))
    start, end = complete_moment(50, 54, words, min_len=15, max_len=60)
    assert end - start >= 15 and end >= 66


# ---------- swear masking ----------
@pytest.mark.parametrize("raw, shown", [
    ("fucking", "f**cking"), ("FUCK!", "F**CK!"), ("motherfucker", "motherf**cker"), ("bullshit", "bullsh**t"),
    ("asshole", "a**hole"), ("bitches", "b**tches"),
    ("class", "class"), ("assassin", "assassin"), ("cockpit", "cockpit"), ("Mississippi", "Mississippi"), ("Dickens", "Dickens"),
])
def test_censor(raw, shown):
    assert censor_text(raw) == shown


def test_censor_words_keeps_timings():
    words = [{"word": "what", "start": 0.0, "end": 0.3}, {"word": "the", "start": 0.3, "end": 0.5}, {"word": "fuck", "start": 0.5, "end": 0.9}]
    masked = censor_words(words)
    assert [w["word"] for w in masked] == ["what", "the", "f**ck"] and masked[2]["start"] == 0.5
    assert words[2]["word"] == "fuck"  # the stored transcript is untouched
    assert has_swearing(words) and not has_swearing(masked[:2])


# ---------- hooks ----------
def test_hook_library_reaches_the_prompt():
    block = hooks.prompt_block()
    assert all(h.id in block for h in hooks.HOOK_TYPES)


def test_fallback_hooks_fit_the_moment():
    fail = hooks.fallback_hooks("fail", "NickEh30", "Fortnite", ["oh", "no"], seed=1)
    assert fail["hook_type"] == "fail" and fail["text_hook"] and fail["caption_hook"]
    quote = hooks.fallback_hooks("reaction", "NickEh30", None, [], seed=1)
    assert quote["hook_type"] in hooks.BY_ID and "{" not in quote["text_hook"]


def test_post_caption_leads_with_the_caption_hook():
    clip = SimpleNamespace(title="Title", hashtags=["#fyp"], context_json={"caption_hook": "He thinks it's a prank... 😂"})
    assert publisher.caption_text(clip) == "He thinks it's a prank... 😂\n\n#fyp"
    clip.context_json = {}
    assert publisher.caption_text(clip) == "Title\n\n#fyp"


# ---------- finishing ----------
def test_finish_options_default_on_and_can_be_switched_off():
    assert finish.options(None) == {"censor": True, "hook": True, "sfx": True}
    assert finish.options({"finish": {"sfx": False}}) == {"censor": True, "hook": True, "sfx": False}


def test_screen_hook_drops_emoji_and_masks():
    assert finish.screen_hook({"text_hook": "He lost his shit 😭"}, censor=True) == "He lost his sh**t"
    assert finish.screen_hook({"text_hook": "He lost his shit 😭"}, censor=False) == "He lost his shit"
    assert finish.screen_hook({}, censor=True) is None


def test_sound_plan_is_light_and_fits_the_moment():
    words = [{"word": w, "start": t, "end": t + 0.3} for t, w in [(2.0, "NO"), (5.0, "WAY"), (5.5, "BRO"), (9.0, "WHAT")]]
    curve = [0.1] * 40
    curve[30] = 1.0  # the loud reaction, 15 s into a 20 s clip
    plan = finish.plan_sfx(duration=20, event_type="fail", mood="funny", words=words, hype_words=["NO", "WAY", "WHAT"], curve=curve)
    names = [p["name"] for p in plan]
    assert plan[0] == {"name": "whoosh", "at": 0.0}
    assert "record_scratch" in names  # a fail's payoff sound
    payoff = next(p for p in plan if p["name"] == "record_scratch")
    assert 14.5 <= payoff["at"] <= 15.6  # on the loudest moment
    assert names.count("pop") <= finish.MAX_POPS
    ats = [p["at"] for p in plan]
    assert all(b - a >= finish.MIN_GAP_S for a, b in zip(ats, ats[1:]))
    assert finish.plan_sfx(duration=2, event_type="fail", mood=None, words=[], hype_words=[]) == []


def _style(name="Red Box"):
    from app.services.caption.styles import PRESET_STYLES

    p = next(s for s in PRESET_STYLES if s["name"] == name)
    return StyleSpec.of(CaptionStyle(name=p["name"], font_name=p["font_name"], font_size=p["font_size"], uppercase=p["uppercase"],
                                     animation_type=p["animation_type"], options_json=p["options"]))


def test_hook_text_is_drawn_for_the_first_seconds():
    words = [{"word": "hello", "start": 0.2, "end": 0.6}, {"word": "there", "start": 0.6, "end": 1.0}]
    with_hook = ASSGenerator().generate(words=words, style=_style(), clip_end_s=5, hook_text="Wait for it...", hook_seconds=3)
    hook_lines = [line for line in with_hook.splitlines() if "Wait for it..." in line]
    assert hook_lines and all(",0:00:00.00,0:00:03.00," in line for line in hook_lines)
    assert "Wait for it" not in ASSGenerator().generate(words=words, style=_style(), clip_end_s=5)


def test_burn_mixes_sound_effects_over_the_clip(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "storage"))
    src = tmp_path / "raw.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc=size=270x480:rate=30:duration=3", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-shortest", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)], timeout=60)
    ass = tmp_path / "subs.ass"
    gen = ASSGenerator()
    gen.generate(words=[{"word": "boom", "start": 0.5, "end": 1.0}], style=_style("Clean"), clip_end_s=3, output_file=ass, hook_text="Wait for it")
    out = burn_subtitles(src, ass, tmp_path / "out.mp4", sfx=finish.sfx_inputs([{"name": "whoosh", "at": 0}, {"name": "boom", "at": 1.5}]))
    from app.core.media import probe

    duration, has_video = probe(out)
    assert has_video and 2.8 <= duration <= 3.3  # the effects don't make the clip longer


# ---------- API: switches and finishing plain clips ----------
@pytest.fixture
def api(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    user = User(email="finish@test.local", password_hash="mock")
    db.add(user)
    style = CaptionStyle(name="Red Box", is_preset=True, font_name="Montserrat 900")
    db.add(style)
    db.commit()
    test_app = FastAPI()
    test_app.include_router(clips_api.router, prefix="/api")
    test_app.include_router(inbox_api.router, prefix="/api")
    test_app.dependency_overrides[get_owner] = lambda: user
    test_app.dependency_overrides[get_db] = lambda: db
    yield TestClient(test_app), db, user, style
    db.close()


def _clip(db, user, **kw) -> Clip:
    clip = Clip(user_id=user.id, start_s=0, end_s=20, title="c", status=ClipStatus.READY, caption_mode=CaptionMode.PLATFORM_NATIVE,
                raw_file_path="raw.mp4", review_status="pending", **kw)
    db.add(clip)
    db.commit()
    return clip


def test_caption_request_saves_the_finishing_switches(api, monkeypatch):
    client, db, user, style = api
    clip = _clip(db, user, context_json={"text_hook": "Wait for it", "finish": {"hook": True}})
    monkeypatch.setattr(clips_api, "media_exists", lambda p: True)
    burned = []
    monkeypatch.setattr(clips_api, "process_clip_captioning", lambda *a, **k: burned.append(a))
    res = client.post(f"/api/clips/{clip.id}/caption?async_burn=true", json={"style_id": style.id, "censor": False, "sfx": False})
    assert res.status_code == 200
    db.refresh(clip)
    assert clip.context_json["finish"] == {"hook": True, "censor": False, "sfx": False}
    assert clip.context_json["text_hook"] == "Wait for it" and burned


def test_inbox_queues_only_plain_clips_for_finishing(api, monkeypatch):
    client, db, user, _ = api
    plain = _clip(db, user, transcript_json=[{"word": "fuck", "start": 0, "end": 0.4}])
    done = _clip(db, user, context_json={"text_hook": "Wait for it"})
    done.caption_mode = CaptionMode.BURNED
    db.commit()
    monkeypatch.setattr(inbox_api, "media_exists", lambda p: True)
    submitted = []
    monkeypatch.setattr(inbox_api._finisher, "submit", lambda fn, cid: submitted.append(cid))
    inbox_api._queued.clear()

    assert client.post("/api/inbox/finish").json() == {"queued": 1}
    assert submitted == [plain.id]
    assert client.post("/api/inbox/finish").json() == {"queued": 1} and submitted == [plain.id]  # not queued twice
    items = {c["id"]: c for c in client.get("/api/inbox").json()}
    assert items[plain.id]["swearing"] is True and items[done.id]["swearing"] is False


# ---------- producer: lengths and live segments ----------
def _job(**kw):
    base = dict(job_id=None, user_id=1, src=Path("seg.mp4"), duration=600, count=3, clip_seconds=0, layout="blur", title="t", source_ctx={})
    return producer.ProducerJob(**{**base, **kw})


def test_producer_prompt_follows_the_length_and_origin():
    live = producer._system_prompt(_job(brief={"origin": "live"}), None)
    assert "as long as its moment needs" in live and "cut nothing" in live and "always cut at least one" not in live
    imported = producer._system_prompt(_job(job_id=4, clip_seconds=30), None)
    assert "10-30s" in imported and "always cut at least one" in imported
    assert _job(stream_id=7, name="stream_7").file_stem == "stream_7" and _job(job_id=4).file_stem == "import_4"
