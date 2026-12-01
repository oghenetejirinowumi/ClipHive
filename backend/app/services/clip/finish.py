"""Finishing a clip for posting: captions burned in, a text hook on screen for the first
seconds, a few sound effects, and swear words masked in the captions.

The producer finishes every clip it makes (settings.finish_clips), so the inbox shows clips
that are ready to post. Each part can be switched off per clip (context_json["finish"]); the
clean cut is kept as raw_file_path, so finishing again never stacks or loses quality.

Sound design is deliberately light, like a good editor's: a whoosh as the hook lands, one
payoff sound on the loudest moment (chosen by what kind of moment it is) and at most two pops
on hype words. Effects come from the built-in library (services/editor/sfx.py: made in code,
no licensing).
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from app.services.caption.censor import censor_text

logger = logging.getLogger("cliphive.finish")

DEFAULTS = {"censor": True, "hook": True, "sfx": True}
HOOK_SECONDS = 3.0
MAX_POPS = 2
MIN_GAP_S = 1.5  # effects closer than this crowd each other
VOLUME = {"whoosh": 0.35, "pop": 0.4}
DEFAULT_VOLUME = 0.5

# The payoff sound by kind of moment (context engine event_type), else by mood.
PAYOFF_SOUND = {
    "fail": "record_scratch", "funny_fail": "record_scratch",
    "reaction": "boom", "rant": "boom", "chill_story": "boom",
    "discussion": "ding", "tip": "ding", "tutorial_tip": "ding",
    "clutch": "bass_drop", "ace": "bass_drop", "win": "bass_drop",
}
MOOD_SOUND = {"funny": "boom", "hype": "impact", "suspense": "boom", "educational": "ding", "chill": "pop"}

# Colour emoji can't be drawn by the subtitle renderer; they stay in the post caption instead.
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍⬀-⯿]")


def options(ctx: dict | None) -> dict:
    """This clip's finishing switches, defaults filled in."""
    chosen = (ctx or {}).get("finish") or {}
    return {k: bool(chosen.get(k, v)) for k, v in DEFAULTS.items()}


def screen_hook(ctx: dict | None, censor: bool) -> str | None:
    """The text hook as drawn on the video: no emoji, swear words masked when censoring."""
    text = str((ctx or {}).get("text_hook") or "").strip()
    text = re.sub(r"\s+", " ", _EMOJI.sub("", text)).strip().strip('"').strip()
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/")
    if not text:
        return None
    return censor_text(text) if censor else text


def _peak(curve: list[float], duration: float, after: float) -> float:
    """Time of the loudest moment after `after` (the reaction, the shout), else 60% in."""
    if curve and duration > 0:
        step = duration / len(curve)
        best = max(range(len(curve)), key=lambda i: (curve[i] if after <= (i + 0.5) * step <= duration - 0.4 else -1))
        if after <= (best + 0.5) * step <= duration - 0.4:
            return round((best + 0.5) * step, 2)
    return round(min(max(after, duration * 0.6), max(0.0, duration - 0.5)), 2)


def plan_sfx(*, duration: float, event_type: str | None, mood: str | None, words: list[dict] | None,
             hype_words: list[str] | None, curve: list[float] | None = None) -> list[dict]:
    """Where the effects go, in clip time: [{"name", "at"}], sorted."""
    if duration < 3:
        return []
    plan = [{"name": "whoosh", "at": 0.0}]
    payoff = PAYOFF_SOUND.get((event_type or "").lower()) or MOOD_SOUND.get((mood or "").lower()) or "boom"
    plan.append({"name": payoff, "at": _peak(curve or [], duration, after=min(HOOK_SECONDS, duration / 3))})
    hype = {h.upper().strip("!?,.") for h in hype_words or [] if h}
    pops = 0
    for w in words or []:
        text = str(w.get("word", "")).upper().strip("!?,.\"'")
        at = round(float(w.get("start", 0)), 2)
        if pops >= MAX_POPS or text not in hype or at < 1.0 or at > duration - 0.3:
            continue
        if all(abs(at - p["at"]) >= MIN_GAP_S for p in plan):
            plan.append({"name": "pop", "at": at})
            pops += 1
    return sorted(plan, key=lambda p: p["at"])


def sfx_inputs(plan: list[dict]) -> list[tuple[Path, float, float]]:
    """(wav file, start time, volume) for each planned effect. A sound with a lead-in (a
    riser) starts early so its hit lands on the moment."""
    from app.services.editor import sfx

    durations = sfx.ensure_library()
    out = []
    for p in plan:
        name = p.get("name")
        if name not in sfx.LIBRARY or name not in durations:
            continue
        lead = sfx.LIBRARY[name][0].lead
        out.append((sfx.sfx_dir() / f"{name}.wav", max(0.0, float(p.get("at", 0)) - lead), VOLUME.get(name, DEFAULT_VOLUME)))
    return out
