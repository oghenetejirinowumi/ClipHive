"""Format selection and probe retries for link imports. No network calls."""

from __future__ import annotations

import pytest
from app.services.ingest import downloader as d

AUDIO_FMT = {"format_id": "249", "vcodec": "none", "acodec": "opus", "abr": 50}
COMBINED = {"format_id": "96", "vcodec": "avc1", "acodec": "mp4a", "height": 1080}


def yt(formats):
    return {"extractor_key": "Youtube", "formats": formats, "title": "t"}


def test_has_audio_only():
    assert d.has_audio_only(yt([COMBINED, AUDIO_FMT]))
    assert not d.has_audio_only(yt([COMBINED]))


def test_fallbacks_never_pick_best_quality_video():
    for fmt in (d.AUDIO, d.ANALYSIS_AUDIO):
        assert fmt.split("/")[-1] == "w"


def test_probe_retries_until_audio_only_streams_appear(monkeypatch):
    answers = [yt([COMBINED]), yt([COMBINED, AUDIO_FMT])]
    calls = []

    def fake(url, *, browser_cookies=False):
        calls.append(url)
        return answers[len(calls) - 1]

    monkeypatch.setattr(d, "_probe", fake)
    info = d.probe_url("https://youtu.be/x")
    assert d.has_audio_only(info) and len(calls) == 2


@pytest.mark.parametrize("info", [yt([COMBINED, AUDIO_FMT]), {"extractor_key": "Twitch", "formats": [COMBINED]}])
def test_probe_does_not_retry_when_not_needed(monkeypatch, info):
    calls = []
    monkeypatch.setattr(d, "_probe", lambda url, **kw: calls.append(url) or info)
    d.probe_url("https://example.com/v")
    assert len(calls) == 1


def test_probe_gives_up_after_retries(monkeypatch):
    calls = []
    monkeypatch.setattr(d, "_probe", lambda url, **kw: calls.append(url) or yt([COMBINED]))
    info = d.probe_url("https://youtu.be/x")
    assert not d.has_audio_only(info)
    assert len(calls) == 1 + d.AUDIO_PROBE_RETRIES


# ---- long VODs and dropped connections ----

TWITCH_AUDIO = {"format_id": "Audio_Only", "vcodec": "none", "acodec": "mp4a", "protocol": "m3u8_native"}


def twitch(duration):
    return {"extractor_key": "TwitchVod", "formats": [TWITCH_AUDIO], "title": "t", "duration": duration}


def capture_fetch(monkeypatch):
    calls = []
    monkeypatch.setattr(d, "_fetch", lambda info, out, stem, fmt, **kw: calls.append(kw) or out / "audio.mp4")
    return calls


def test_long_vod_whole_track_uses_the_resumable_native_download(monkeypatch, tmp_path):
    # A 9 h 48 min VOD with no import cap used to go through ffmpeg's one-piece-at-a-time range fetch.
    calls = capture_fetch(monkeypatch)
    d.fetch_audio(twitch(35328), tmp_path, 35328)
    assert "sections" not in calls[0]


def test_long_vod_with_an_import_cap_fetches_just_that_range(monkeypatch, tmp_path):
    calls = capture_fetch(monkeypatch)
    d.fetch_audio(twitch(35328), tmp_path, 3600)
    assert calls[0]["sections"] == [(0, 3600)]


def test_backoff_takes_yt_dlps_keyword_and_is_capped():
    # yt-dlp calls retry sleep functions as fn(n=...): a different name crashed the first retry.
    assert d._backoff(n=0) == 1
    assert d._backoff(n=3) == 8
    assert d._backoff(n=12) == 15


class _FailingYDL:
    def __init__(self, message):
        self.message = message

    def __call__(self, opts):
        self.opts = opts
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def process_ie_result(self, info, download):
        raise d.DownloadError(self.message)


@pytest.mark.parametrize("message", [
    "Got error: HTTPSConnectionPool(host='x.cloudfront.net', port=443): Read timed out. (read timeout=20.0)",
    "Failed to resolve 'x.cloudfront.net' ([Errno 11001] getaddrinfo failed)",
])
def test_connection_drops_are_network_errors(monkeypatch, tmp_path, message):
    fake = _FailingYDL(message)
    monkeypatch.setattr(d, "YoutubeDL", fake)
    with pytest.raises(d.NetworkError):
        d._fetch(twitch(600), tmp_path, "audio", d.ANALYSIS_AUDIO)
    assert fake.opts["concurrent_fragment_downloads"] > 1  # Twitch pieces in parallel
    assert fake.opts["retry_sleep_functions"]["fragment"](n=1) == 2


def test_a_bad_video_is_not_a_network_error(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "YoutubeDL", _FailingYDL("ERROR: This video is private"))
    with pytest.raises(d.IngestError) as err:
        d._fetch(twitch(600), tmp_path, "audio", d.ANALYSIS_AUDIO)
    assert not isinstance(err.value, d.NetworkError)


def test_youtube_keeps_its_polite_single_stream_download(monkeypatch, tmp_path):
    fake = _FailingYDL("ERROR: private video")
    monkeypatch.setattr(d, "YoutubeDL", fake)
    monkeypatch.setattr(d, "_guard", lambda url: None)
    with pytest.raises(d.IngestError):
        d._fetch(yt([AUDIO_FMT]), tmp_path, "audio", d.ANALYSIS_AUDIO)
    assert "concurrent_fragment_downloads" not in fake.opts


def test_pipeline_resumes_after_a_dropped_connection(monkeypatch, tmp_path):
    from app.services.ingest import pipeline

    monkeypatch.setattr(pipeline, "RESUME_WAIT_S", 0)
    monkeypatch.setattr(pipeline, "_update", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_check", lambda job_id: None)
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise d.NetworkError()
        return tmp_path / "audio.mp4"

    assert pipeline._resuming(1, "audio", flaky) == tmp_path / "audio.mp4"
    assert len(attempts) == 3

    attempts.clear()
    with pytest.raises(d.NetworkError):  # still down after every retry: the job fails, files kept
        pipeline._resuming(1, "audio", lambda: attempts.append(1) or (_ for _ in ()).throw(d.NetworkError()))
    assert len(attempts) == pipeline.RESUME_ATTEMPTS
