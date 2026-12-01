"""API endpoints for Clips and Caption processing."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from app.config import settings
from app.api.deps import Owner
from app.core.media import local_media, media_exists, media_path, public_path, remove_media, storage_root
from app.db import SessionLocal, get_db
from app.models.caption_style import CaptionStyle
from app.models.clip import Clip
from app.models.enums import CaptionMode, ClipStatus, PostPlatform
from app.schemas.clip import (
    AIPackResponse,
    CaptionRequest,
    ClipRead,
    ClipUpdate,
    ThumbnailFrame,
    ThumbnailRequest,
    TranscriptResponse,
    TranscriptUpdate,
)
from app.services.ai.context_engine import (
    GAME_SIGNATURES,
    ClipContext,
    apply_context_to_clip,
    extract_clip_context,
)
from app.services.agents.learning import record_feedback
from app.services.caption.clip_transcript import transcribe_clip
from app.services.ai.viral_studio import generate_viral_metadata
from app.services.caption.ass_generator import ASSGenerator
from app.services.caption.burner import burn_subtitles
from app.services.caption.censor import censor_words
from app.services.caption.fonts import FONTS_DIR
from app.services.clip.clip_locks import clip_lock
from app.services.clip.detector import energy_curve
from app.services.trends.queries import match_clip_to_trends
from app.services.trends.social_search import SocialSearchUnavailable, find_social_trends
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/clips", tags=["clips"])

# Under STORAGE_DIR (served at /storage), so it lands on the persistent disk in production.
STORAGE_DIR = storage_root()
STORAGE_CLIPS_DIR = STORAGE_DIR / "clips"
STORAGE_SUBS_DIR = STORAGE_DIR / "subtitles"

STORAGE_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
STORAGE_SUBS_DIR.mkdir(parents=True, exist_ok=True)


def ensure_clip_transcript(clip: Clip, db: Session) -> list[dict]:
    """Return the clip's transcript words, transcribing the raw media if not yet done."""
    if clip.transcript_json:
        return clip.transcript_json
    src = local_media(clip.raw_file_path) if clip.raw_file_path else None
    if not src or not src.is_file():
        src = local_media(clip.file_path) if clip.file_path else None
    if src and src.is_file():
        try:
            logger.info("Auto-transcribing clip %s from %s", clip.id, src)
            words = transcribe_clip(src, clip.context_json)
            clip.transcript_json = [w.model_dump() for w in words]
            db.commit()
            db.refresh(clip)
            return clip.transcript_json
        except Exception as err:
            logger.warning("Auto-transcription failed for clip %s: %s", clip.id, err)
    return []


@router.get("", response_model=list[ClipRead])
def list_clips(user: Owner, status: ClipStatus | None = None, transcripts: bool = True, db: Session = Depends(get_db)):
    """Lists clips, optionally filtered by status (e.g. ?status=ready).

    ?transcripts=false leaves out each clip's word list: about 87% of the response, and pages
    that poll this list (the Hub, every 15 s) only need one clip's words, fetched when it's opened."""
    query = db.query(Clip).filter(Clip.user_id == user.id)
    if status:
        query = query.filter(Clip.status == status)
    clips = query.order_by(Clip.created_at.desc()).all()
    if transcripts:
        return clips
    return [ClipRead.model_validate(c).model_copy(update={"transcript_json": None}) for c in clips]


@router.get("/{clip_id}", response_model=ClipRead)
def get_clip(clip_id: int, user: Owner, db: Session = Depends(get_db)):
    """Returns a single clip by ID. (No transcribing here: a read must stay fast, and a failing
    transcription would be retried on every view. GET /{id}/transcript does that work.)"""
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    return clip


@router.get("/{clip_id}/transcript", response_model=TranscriptResponse)
def get_clip_transcript(clip_id: int, user: Owner, db: Session = Depends(get_db)):
    """Returns the full transcript for a clip, generating it via Whisper if missing."""
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    words = ensure_clip_transcript(clip, db)
    text = " ".join(w["word"] for w in words if isinstance(w, dict) and "word" in w)
    return TranscriptResponse(
        clip_id=clip.id,
        text=text,
        words=words or [],
        count=len(words or []),
    )


@router.patch("/{clip_id}/transcript", response_model=TranscriptResponse)
def update_clip_transcript(clip_id: int, body: TranscriptUpdate, user: Owner, db: Session = Depends(get_db)):
    """Update words or full text of a clip's transcript (for editing typos before burning)."""
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    if body.words is not None:
        clip.transcript_json = [w.model_dump() for w in body.words]
    elif body.text is not None:
        words_list = body.text.split()
        dur = clip.duration_s if clip.duration_s > 0 else 30.0
        step = dur / max(1, len(words_list))
        clip.transcript_json = [
            {"word": w, "start": round(i * step, 2), "end": round((i + 1) * step, 2), "confidence": 1.0}
            for i, w in enumerate(words_list)
        ]
    db.commit()
    db.refresh(clip)
    words = clip.transcript_json or []
    text = " ".join(w["word"] for w in words if isinstance(w, dict) and "word" in w)
    return TranscriptResponse(clip_id=clip.id, text=text, words=words, count=len(words))


@router.get("/{clip_id}/thumbnail/frames", response_model=list[ThumbnailFrame])
def thumbnail_frames(clip_id: int, user: Owner, db: Session = Depends(get_db)) -> list[dict]:
    """The clip's three best distinct frames for a thumbnail, best first."""
    import base64

    from app.core.media import MediaError
    from app.services.clip.thumbnail import candidate_frames

    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    src = local_media(clip.raw_file_path)
    if not clip.raw_file_path or not src.is_file():
        raise HTTPException(status_code=410, detail="The clip's video is no longer on disk.")
    try:
        frames = candidate_frames(src, duration=clip.duration_s or None)
    except MediaError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    return [{"t": f.t, "score": f.score, "preview": "data:image/jpeg;base64," + base64.b64encode(f.preview).decode()} for f in frames]


@router.post("/{clip_id}/thumbnail", response_model=ClipRead)
def make_thumbnail(clip_id: int, body: ThumbnailRequest, user: Owner, db: Session = Depends(get_db)):
    """Make (or remake) the clip's thumbnail: a frame plus a 2-4 word hook. Saved on
    context_json["thumbnail"] ({path, text, frame_s})."""
    from app.core.media import MediaError
    from app.services.clip.thumbnail import make_for_clip

    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    try:
        thumb = make_for_clip(clip, t=body.frame_s, text=(body.text or "").strip() or None)
    except MediaError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    clip.context_json = {**(clip.context_json or {}), "thumbnail": thumb}
    db.commit()
    db.refresh(clip)
    return clip


@router.get("/{clip_id}/trend-match")
def get_clip_trend_matches(
    user: Owner,
    clip_id: int,
    platform: PostPlatform = Query(default=PostPlatform.YOUTUBE),
    region: str = Query(default="NG", pattern="^(NG|US)$"),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")
    return {
        "clip_id": clip.id,
        "region": region.upper(),
        "platform": platform.value,
        "matches": match_clip_to_trends(db, clip, platform.value, region.upper()),
    }


@router.patch("/{clip_id}", response_model=ClipRead)
def update_clip(clip_id: int, payload: ClipUpdate, user: Owner, db: Session = Depends(get_db)):
    """Updates clip metadata like title and hashtags."""
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    # Log edits so the agents learn this creator's taste (services/agents/learning.py).
    feedback: list[tuple[str, dict, dict]] = []
    if payload.title is not None and payload.title != clip.title:
        feedback.append(("title_edit", {"title": clip.title}, {"title": payload.title}))
    if payload.description is not None and payload.description != clip.description:
        feedback.append(("description_edit", {"description": clip.description}, {"description": payload.description}))
    if payload.hashtags is not None and list(payload.hashtags) != list(clip.hashtags or []):
        feedback.append(("hashtag_edit", {"hashtags": clip.hashtags or []}, {"hashtags": payload.hashtags}))
    if payload.caption_style_id is not None and payload.caption_style_id != clip.caption_style_id:
        feedback.append(_style_feedback(db, clip.caption_style_id, payload.caption_style_id))

    if payload.title is not None:
        clip.title = payload.title
    if payload.description is not None:
        clip.description = payload.description
    if payload.hashtags is not None:
        clip.hashtags = payload.hashtags
    if payload.caption_style_id is not None:
        clip.caption_style_id = payload.caption_style_id
    if payload.caption_mode is not None:
        clip.caption_mode = payload.caption_mode

    db.commit()
    db.refresh(clip)
    for kind, before, after in feedback:
        record_feedback(db, clip.user_id, clip, kind, before, after)
    return clip


def _style_feedback(db: Session, old_id: int | None, new_id: int) -> tuple[str, dict, dict]:
    old = db.get(CaptionStyle, old_id) if old_id else None
    new = db.get(CaptionStyle, new_id)
    return ("style_change", {"style": old.name if old else None}, {"style": new.name if new else None})


@router.get("/{clip_id}/context")
def get_clip_context_endpoint(
    user: Owner,
    clip_id: int,
    platform: str = "tiktok",
    db: Session = Depends(get_db),
):
    """Returns the extracted context (game/topic, mood, event type, rationale, matched hashtags)."""
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    if clip.context_json and clip.context_json.get("summary"):
        return clip.context_json

    context = extract_clip_context(clip, db, platform=platform)
    apply_context_to_clip(clip, db, context)
    return clip.context_json


@router.get("/{clip_id}/social-trends")
def get_clip_social_trends(
    user: Owner,
    clip_id: int,
    platform: str = Query(default="tiktok", pattern="^(tiktok|youtube)$"),
    refresh: bool = False,
    db: Session = Depends(get_db),
):
    """Popular hashtags and caption ideas from short videos similar to this clip.

    Reads the clip's context (transcribing it first if needed), searches YouTube
    Shorts for matching videos, and returns hashtags ranked by how much the videos
    using them were watched. Does not change the clip; save picks with PATCH.
    """
    if not settings.social_search_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Similar-video search isn't available right now.",
        )
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    saved = dict(clip.context_json or {})
    cached = saved.get("social_trends")
    if cached and not refresh and cached.get("platform") == platform:
        return _social_response(clip, saved, cached)

    if saved.get("summary"):
        context = ClipContext(**saved)
    else:
        context = extract_clip_context(clip, db, platform=platform)
        saved.update(context.model_dump())

    try:
        result = find_social_trends(
            game_or_topic=context.game_or_topic,
            event_type=context.event_type,
            creator=context.creator,
            summary=context.summary,
            clip_title=clip.title,
            suggested_title=context.viral_title,
            topic_keywords=GAME_SIGNATURES.get(context.game_or_topic, []),
            platform=platform,
            refresh=refresh,
        )
    except SocialSearchUnavailable as exc:
        logger.warning("Social search unavailable for clip %s: %s", clip_id, exc)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="We couldn't look up similar videos right now. Please try again later.")

    saved["social_trends"] = result.model_dump()
    clip.context_json = saved  # reassign so SQLAlchemy sees the JSON change
    db.commit()
    db.refresh(clip)
    return _social_response(clip, saved, saved["social_trends"])


def _social_response(clip: Clip, context: dict, trends: dict) -> dict:
    return {
        "clip_id": clip.id,
        "current_title": clip.title,
        "current_hashtags": clip.hashtags or [],
        "context": {
            key: context.get(key)
            for key in ("summary", "game_or_topic", "event_type", "mood", "creator")
        },
        **trends,
    }


@router.post("/{clip_id}/ai-pack", response_model=AIPackResponse)
@router.post("/{clip_id}/analyze-context", response_model=AIPackResponse)
def generate_ai_metadata(
    user: Owner,
    clip_id: int,
    platform: str = "tiktok",
    db: Session = Depends(get_db),
):
    """
    Reads clip transcript and generates viral packaging (titles, descriptions, hashtags),
    saving titles[0], descriptions[0], and hashtags onto the clip.
    """
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    try:
        from app.services.ai.ai_pack import apply_ai_pack_to_clip, generate_ai_pack_data

        pack = generate_ai_pack_data(clip, db, platform=platform)
        apply_ai_pack_to_clip(clip, db, pack)
        return pack
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"AI packaging failed for clip {clip_id}: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="We couldn't generate titles and hashtags right now. Please try again.",
        )


def process_clip_captioning(
    clip_id: int,
    style_id: int,
    caption_mode: CaptionMode,
    position_y: int | None = None,
) -> bool:
    """Worker routine to transcribe, AI package, and burn video for a clip. Returns False if it failed.

    Holds the clip's lock: a just-cut studio clip may still be transcribing in the background,
    and this waits for that transcript rather than making a second one."""
    with clip_lock(clip_id), SessionLocal() as db:
        clip = db.query(Clip).filter(Clip.id == clip_id).first()
        style = db.query(CaptionStyle).filter(CaptionStyle.id == style_id).first()
        if not clip or not clip.raw_file_path:
            return False
        local_media(clip.raw_file_path)  # fetched from S3 if this instance doesn't have it
        explicit_style = style is not None
        if not style and clip.caption_style_id:
            style = (
                db.query(CaptionStyle)
                .filter(CaptionStyle.id == clip.caption_style_id)
                .first()
            )
        if not style:
            style = db.query(CaptionStyle).first()
        if not style:
            return False

        try:
            # 1. Transcribe & extract context if not already done
            context = None
            if (
                not clip.transcript_json
                or not clip.context_json
                or not clip.context_json.get("summary")
            ):
                clip.status = ClipStatus.CAPTIONING
                db.commit()
                context = extract_clip_context(clip, db, platform="tiktok")
                apply_context_to_clip(clip, db, context)
            else:
                try:
                    from app.services.ai.context_engine import ClipContext

                    context = ClipContext(**clip.context_json)
                except Exception:
                    context = extract_clip_context(clip, db, platform="tiktok")
                    apply_context_to_clip(clip, db, context)

            # No style asked for: use the one packaging just chose for this clip.
            if not explicit_style and clip.caption_style_id and clip.caption_style_id != style.id:
                style = db.get(CaptionStyle, clip.caption_style_id) or style
            # Packaged before hooks existed (or the model left them out): fill them from the library.
            if not (clip.context_json or {}).get("text_hook"):
                from app.services.ai.hooks import fallback_hooks

                filled = dict(clip.context_json or {})
                spoken = [str(w.get("word", "")) for w in clip.transcript_json or [] if isinstance(w, dict)]
                filled.update(fallback_hooks(filled.get("event_type") or "", filled.get("creator"), filled.get("game_or_topic"), spoken, seed=clip.id))
                filled.setdefault("why_clipped", filled.get("agent_reason") or filled.get("summary") or "")
                clip.context_json = filled
                db.commit()

            hype_words = (
                context.hype_words
                if context and context.hype_words
                else ["CLUTCH", "OMG", "NO WAY"]
            )

            # 2. Track desired vertical position for captions
            target_pos = position_y
            if target_pos is None and clip.context_json:
                target_pos = clip.context_json.get("caption_position_y")

            # 3. Clean platform-native vs Burned
            if caption_mode == CaptionMode.PLATFORM_NATIVE:
                clip.file_path = public_path(Path(clip.raw_file_path))
                clip.caption_mode = CaptionMode.PLATFORM_NATIVE
                clip.caption_style_id = style.id
                clip.status = ClipStatus.READY
                clip.error = None
                if target_pos is not None:
                    ctx = dict(clip.context_json or {})
                    ctx["caption_position_y"] = target_pos
                    clip.context_json = ctx
                db.commit()
                from app.services.ai.ai_pack import auto_run_ai_pack
                auto_run_ai_pack(clip, db)
                return True

            # 4. Burn kinetic captions
            clip.status = ClipStatus.CAPTIONING
            db.commit()

            from app.services.caption.ass_generator import StyleSpec
            spec = StyleSpec.of(style)
            if target_pos is not None:
                spec.options = spec.options.model_copy(update={"position_y": target_pos})
                ctx = dict(clip.context_json or {})
                ctx["caption_position_y"] = target_pos
                clip.context_json = ctx

            # Finishing: masked swear words, the text hook, sound effects (each can be off).
            from app.services.clip import finish

            ctx = dict(clip.context_json or {})
            switches = finish.options(ctx)
            words = censor_words(clip.transcript_json) if switches["censor"] else clip.transcript_json
            sfx_files = []
            if switches["sfx"]:
                plan = ctx.get("sfx_plan")
                if plan is None:
                    try:
                        curve = energy_curve(local_media(clip.raw_file_path), clip.duration_s, buckets=max(8, int(clip.duration_s * 2)))
                    except Exception:
                        curve = []
                    plan = finish.plan_sfx(duration=clip.duration_s, event_type=ctx.get("event_type"), mood=ctx.get("mood"),
                                           words=clip.transcript_json, hype_words=hype_words, curve=curve)
                    ctx["sfx_plan"] = plan
                    clip.context_json = ctx
                sfx_files = finish.sfx_inputs(plan)

            generator = ASSGenerator()
            # Style id + time in the name: safe for any style name, and a re-burn after editing
            # a style gets a new URL instead of a stale browser cache.
            stamp = f"clip_{clip.id}_s{style.id}_{int(time.time())}"
            ass_path = STORAGE_SUBS_DIR / f"{stamp}.ass"
            generator.generate(
                words=words,
                style=spec,
                clip_start_s=0.0,
                clip_end_s=clip.duration_s if clip.duration_s > 0 else None,
                output_file=ass_path,
                hype_words=hype_words,
                emoji_ai=True,
                hook_text=finish.screen_hook(ctx, switches["censor"]) if switches["hook"] else None,
                hook_seconds=min(finish.HOOK_SECONDS, max(1.0, clip.duration_s / 3)),
            )

            final_mp4 = STORAGE_CLIPS_DIR / f"{stamp}.mp4"
            burn_subtitles(
                raw_video_path=clip.raw_file_path,
                ass_subtitle_path=ass_path,
                output_video_path=final_mp4,
                fonts_dir=FONTS_DIR,
                emojis=generator.emojis,
                sfx=sfx_files,
            )
            previous = media_path(clip.file_path) if clip.file_path else None
            if previous and previous.name.startswith(f"clip_{clip.id}_") and previous.parent.resolve() == STORAGE_CLIPS_DIR.resolve() and previous.resolve() != final_mp4.resolve():
                remove_media(previous)

            clip.file_path = public_path(final_mp4)
            clip.caption_style_id = style.id
            clip.caption_mode = CaptionMode.BURNED
            clip.status = ClipStatus.READY
            clip.error = None
            db.commit()
            from app.services.ai.ai_pack import auto_run_ai_pack
            auto_run_ai_pack(clip, db)
            return True

        except Exception as e:
            logger.exception(f"Captioning worker failed for clip {clip_id}: {e}")
            db.rollback()
            # The clean cut is still a finished clip: keep it postable and record why captions failed.
            usable = bool(clip.file_path or clip.raw_file_path) and media_exists(clip.raw_file_path)
            clip.status = ClipStatus.READY if usable else ClipStatus.FAILED
            clip.error = "Adding captions didn't work. Please try again."
            db.commit()
            if clip.status == ClipStatus.READY:
                from app.services.ai.ai_pack import auto_run_ai_pack
                auto_run_ai_pack(clip, db)
            return False


@router.post("/{clip_id}/caption", response_model=ClipRead)
@router.post("/{clip_id}/regenerate-captions", response_model=ClipRead)
def caption_clip(
    user: Owner,
    clip_id: int,
    payload: CaptionRequest,
    background_tasks: BackgroundTasks,
    async_burn: bool = Query(
        default=False, description="Run caption burn in background worker"
    ),
    db: Session = Depends(get_db),
):
    """
    Core C2 Deliverable:
    Transcribes (with gaming vocabulary), proofreads with AI, generates viral title & hashtags,
    styles ASS subtitles with karaoke word-pop and hype animations, burns into 9:16 portrait video.
    """
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found")

    style = db.query(CaptionStyle).filter(CaptionStyle.id == payload.style_id).first()
    if not style:
        raise HTTPException(status_code=404, detail="Caption style not found")

    if not media_exists(clip.raw_file_path):
        raise HTTPException(status_code=400, detail="This clip's video is missing. Please cut it again.")

    if clip.caption_style_id and clip.caption_style_id != style.id:
        record_feedback(db, clip.user_id, clip, *_style_feedback(db, clip.caption_style_id, style.id))

    # Finishing choices are saved on the clip, so every later re-burn keeps them.
    switches = {k: v for k, v in (("censor", payload.censor), ("hook", payload.hook), ("sfx", payload.sfx)) if v is not None}
    if switches or payload.text_hook is not None:
        ctx = dict(clip.context_json or {})
        if switches:
            ctx["finish"] = {**(ctx.get("finish") or {}), **switches}
        if payload.text_hook is not None:
            ctx["text_hook"] = payload.text_hook.strip()
        clip.context_json = ctx
        db.commit()

    if async_burn:
        clip.status = ClipStatus.CAPTIONING
        db.commit()
        db.refresh(clip)
        background_tasks.add_task(
            process_clip_captioning, clip_id, payload.style_id, payload.caption_mode, payload.position_y
        )
        return clip

    # Synchronous execution
    ok = process_clip_captioning(clip_id, payload.style_id, payload.caption_mode, payload.position_y)
    db.refresh(clip)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=clip.error or "Caption generation failed.",
        )
    return clip
