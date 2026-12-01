"""Caption words appear when they're heard, the transcriber is primed for the video, and
word-timed styles never show a word before it's said."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
from app.schemas.caption_style import CaptionOptions
from app.schemas.clip import TranscriptWord
from app.services.caption import clip_transcript
from app.services.caption.ass_generator import ASSGenerator, StyleSpec


def _audio(path: Path, pattern: list[tuple[float, bool]]) -> Path:
    """A 16 kHz WAV of (seconds, sound?) parts: noise for sound, near-silence otherwise."""
    rng = np.random.default_rng(0)
    parts = [(rng.normal(0, 0.3 if loud else 0.002, int(16000 * s))) for s, loud in pattern]
    samples = (np.clip(np.concatenate(parts), -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(samples.tobytes())
    return path


def test_a_word_starting_in_silence_moves_to_its_sound(tmp_path):
    media = _audio(tmp_path / "a.wav", [(1.0, True), (1.0, False), (1.5, True)])  # pause 1.0-2.0 s
    words = [
        TranscriptWord(word="Before", start=0.1, end=0.9),
        TranscriptWord(word="after", start=1.4, end=2.4),  # Whisper put it in the pause
        TranscriptWord(word="pause", start=2.5, end=2.9),
    ]
    out = clip_transcript.refine_onsets(media, words)
    assert out[0].start == 0.1  # already on sound: untouched
    assert 1.95 <= out[1].start <= 2.1  # moved to where the sound comes back, not before
    assert out[2].start == 2.5
    assert [w.word for w in out] == ["Before", "after", "pause"]


def test_unreadable_audio_leaves_words_alone(tmp_path):
    words = [TranscriptWord(word="hi", start=0.2, end=0.5)]
    assert clip_transcript.refine_onsets(tmp_path / "missing.mp4", words) == words


def test_vocabulary_has_the_videos_names_and_nigerian_words(monkeypatch):
    ctx = {"source": "youtube", "source_title": "When Life Gives You A Broken Arm ft. FOLA", "creator": "I Said What I Said",
           "source_tags": ["Nigerian podcast", "Zip3"]}
    vocab = clip_transcript.context_vocabulary(ctx)
    assert vocab[0] == "I Said What I Said" and "FOLA" in vocab and "Zip3" in vocab
    assert "wahala" in vocab and "clutch" not in vocab
    gaming = clip_transcript.context_vocabulary({"source": "twitch", "source_title": "ranked grind", "creator": "nickeh30"})
    assert "clutch" in gaming and "wahala" not in gaming


def test_word_styles_show_only_words_already_said():
    words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(["one", "two", "three"])]
    for animation in ("word_pop", "highlight_box", "karaoke", "reveal"):
        style = StyleSpec("Bangers", 110, True, animation, CaptionOptions(words_per_line=3))
        ass = ASSGenerator().generate(words, style)
        texts = [line for line in ass.splitlines() if line.startswith("Dialogue: 3,")]
        first = [t for t in texts if t.split(",")[1] == "0:00:00.00"]
        assert len(first) == 1 and first[0].endswith("ONE"), animation  # only "one" is drawn while it's said
        assert any(t.endswith("THREE") for t in texts), animation


def test_unclear_speech_is_left_out_not_guessed(monkeypatch, tmp_path):
    from app.services.ai import proofreader
    from app.services.transcribe import whisper_service

    heard = [
        TranscriptWord(word="money", start=0.1, end=0.4, confidence=0.8),
        TranscriptWord(word="Zip3", start=0.5, end=0.7, confidence=0.0),  # a loop Whisper itself flags
        TranscriptWord(word="shayano", start=0.8, end=1.0, confidence=0.2),  # unclear
        TranscriptWord(word="today", start=1.1, end=1.4, confidence=0.7),
    ]
    monkeypatch.setattr(whisper_service, "transcribe_video", lambda media, language=None, vocabulary=(): heard)
    monkeypatch.setattr(proofreader, "proofread_transcript", lambda words, glossary=(): list(words))
    out = clip_transcript.transcribe_clip(tmp_path / "none.mp4")
    assert [w.word for w in out] == ["money", "today"]


def test_whisper_rejects_loops_and_non_speech_segments():
    from app.services.transcribe.whisper_service import _segment_confidence

    seg = {"start": 0, "end": 5, "avg_logprob": -0.3}
    assert 0.7 < _segment_confidence([seg], 1.0) < 0.8
    assert _segment_confidence([{**seg, "compression_ratio": 3.1}], 1.0) == 0.0
    assert _segment_confidence([{**seg, "avg_logprob": -1.4, "no_speech_prob": 0.8}], 1.0) == 0.0
