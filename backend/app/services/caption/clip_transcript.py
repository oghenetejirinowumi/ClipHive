"""Caption words for one clip: transcribed from the clip itself, with context, and timed to the
moment each word is actually heard.

Why not reuse the long video's transcript: Whisper's timestamps drift over long audio (each
window is placed by the previous one's timestamps, so errors build up; Bain et al., "WhisperX",
Interspeech 2023), so a clip cut from minute 70 of a podcast got captions that ran early. A
clip's own 15 s - 3 min of audio is transcribed in one short pass instead.

Accuracy for Nigerian speakers: zero-shot ASR is much worse on African-accented English than on
standard benchmarks (Olatunji et al., "AfriSpeech-200", TACL 2023). What helps without training
a model: the full large-v3 model rather than turbo (config GROQ_TRANSCRIBE_MODEL), English as
the language (Pidgin is English-based; leaving it open let Whisper "hear" Arabic or Yoruba and
translate), and NO prompt: OpenAI's prompting guide calls prompts unreliable, and on a Nigerian
podcast they made Whisper hallucinate (see transcribe_clip). The video's names and common
Nigerian English / Pidgin words go to the proofreader instead, which fixes low-confidence words
to those spellings without moving their times and never "corrects" Pidgin into standard English.

Timing: a word never appears before it's heard. Whisper often starts a word at the end of the
silence before it, so after every pause the caption ran early. `refine_onsets` measures the
clip's loudness every 10 ms and moves any word that starts in silence to where its sound
begins (the "suppress silence" idea of stable-ts), never earlier.
"""
from __future__ import annotations

import logging
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from app.config import settings
from app.core.media import ffmpeg_bin
from app.schemas.clip import TranscriptWord

logger = logging.getLogger("cliphive.caption.transcript")

RATE = 16000
HOP_S = 0.01
WIN_S = 0.025
MAX_SHIFT_S = 1.5  # how far a word starting in silence may move to its sound
MIN_WORD_S = 0.08
# Words below this are left out of the captions: exp(-1), the average log-prob under which
# Whisper's own decoder treats a segment as failed. Across a Nigerian podcast's clips only the
# junk fell under it (a "Zip3 Zip3 Zip3" loop, made-up words); clear speech sat at 0.6-0.9.
CLEAR_MIN = 0.37

# Common Nigerian English / Pidgin words, spelled the way Nigerian captions spell them.
NIGERIAN_TERMS = [
    "Naija", "abeg", "wahala", "oya", "omo", "sha", "sef", "abi", "shey", "wetin", "una", "dey", "comot",
    "sabi", "japa", "gist", "ginger", "chop", "pikin", "oga", "ehn", "ehen", "haba", "chai", "kai",
    "wallahi", "jare", "jor", "gbam", "sapa", "shakara", "aproko", "yawa", "kpele", "o ti o", "e don do",
    "no wahala", "how far", "naira", "Lagos", "Abuja", "jollof", "suya", "Afrobeats", "Nollywood",
]
GAMING_TERMS = ["clutch", "headshot", "no scope", "nerf", "buff", "GG", "Pog", "W", "L", "chat"]
_NIGERIAN = re.compile(r"nigeria|naija|9ja|lagos|abuja|ibadan|port harcourt|nollywood|afrobeat|pidgin|yoruba|igbo|hausa|lasgidi", re.I)
_CAPS = re.compile(r"\b[A-Z0-9]{3,}\b")


def context_vocabulary(context: dict | None) -> list[str]:
    """The proofreader's glossary: the video's own names first, then the vocabulary of its kind
    of content (Nigerian English / Pidgin, gaming), so a misheard word gets the right spelling."""
    ctx = context or {}
    title = str(ctx.get("source_title") or "")
    creator = str(ctx.get("creator") or "")
    tags = [str(t) for t in (ctx.get("source_tags") or [])][:8]
    categories = " ".join(str(c) for c in (ctx.get("source_categories") or []))
    about = " ".join([title, creator, " ".join(tags), str(ctx.get("source_description") or ""), categories])

    # Names, not every capitalised title word ("When Life Gives You..."): the creator, tags,
    # ALL-CAPS words and whoever comes after "ft." / "feat." / "with".
    featured = re.findall(r"\b(?:ft|feat|featuring|with)\.?\s+([A-Z][\w'’.-]*(?:\s+[A-Z][\w'’.-]*){0,2})", title)
    names: list[str] = []
    for word in [creator, *featured, *_CAPS.findall(title), *tags]:
        word = word.strip()
        if word and word.lower() not in {n.lower() for n in names}:
            names.append(word)
    terms = names[:12]
    if _NIGERIAN.search(about) or (settings.trends_region_list[:1] == ["NG"] and ctx.get("source") not in ("twitch", "kick")):
        terms += NIGERIAN_TERMS
    if ctx.get("source") in ("twitch", "kick") or "gaming" in categories.lower():
        terms += GAMING_TERMS
    return terms


def _envelope_db(media: Path) -> np.ndarray | None:
    """Loudness (dB) of the clip's audio every HOP_S, or None if it can't be read."""
    try:
        raw = subprocess.run(
            [ffmpeg_bin(), "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
            capture_output=True, timeout=180, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as err:
        logger.warning("Couldn't read audio for caption timing (%s): %s", media, err)
        return None
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    hop, win = int(RATE * HOP_S), int(RATE * WIN_S)
    if x.size < win * 4:
        return None
    sums = np.concatenate([[0.0], np.cumsum(x * x)])
    starts = np.arange(0, x.size - win, hop)
    energy = (sums[starts + win] - sums[starts]) / win
    return 10.0 * np.log10(energy + 1e-10)


def refine_onsets(media: Path, words: Sequence[TranscriptWord]) -> list[TranscriptWord]:
    """Move each word that starts in silence to where its sound begins (never earlier), keeping
    the words in order. Words that already start on sound are left alone."""
    words = list(words)
    db = _envelope_db(media) if words else None
    if db is None:
        return words
    floor, loud = np.percentile(db, 10), np.percentile(db, 90)
    voiced = db > floor + max(6.0, 0.3 * (loud - floor))
    onset = voiced & np.concatenate([voiced[1:], [False]])  # sound held for 20 ms, not a click
    out: list[TranscriptWord] = []
    prev = 0.0
    for k, w in enumerate(words):
        start, end = float(w.start), float(w.end)
        i = int(start / HOP_S)
        if 0 <= i < voiced.size and not voiced[i]:
            limit = start + MAX_SHIFT_S
            if k + 1 < len(words):
                limit = min(limit, max(float(words[k + 1].end), start + 0.1))
            hits = np.flatnonzero(onset[i:min(onset.size, int(limit / HOP_S))])
            if hits.size:
                start = (i + int(hits[0])) * HOP_S
        start = max(start, prev)
        end = max(end, start + MIN_WORD_S)
        out.append(w.model_copy(update={"start": round(start, 3), "end": round(end, 3)}))
        prev = start
    return out


def transcribe_clip(media: Path, context: dict | None = None) -> list[TranscriptWord]:
    """The clip's caption words in clip time: transcribed from its own audio with context,
    proofread, and timed to the sound. Raises when no transcriber works."""
    from app.services.ai.proofreader import proofread_transcript
    from app.services.transcribe.whisper_service import transcribe_video

    # No prompt: in tests on a Nigerian podcast, a prompt of the video's names made Whisper
    # return "PODCAST PODCAST" instead of the speech, and a Pidgin word list made it invent
    # words and drop sentences; with none it was complete and the same every run. The names and
    # words go to the proofreader instead (the post-processing route of OpenAI's guide).
    words = transcribe_video(media, language="en", vocabulary=())
    # Unclear speech stays uncaptioned rather than guessed: a wrong caption reads worse than a gap.
    words = [w for w in words if w.confidence >= CLEAR_MIN]
    if not words:
        return []
    try:
        words = proofread_transcript(words, glossary=context_vocabulary(context))
    except Exception as err:  # proofreading is a bonus
        logger.warning("Caption proofreading skipped: %s", err)
    return refine_onsets(media, words)
