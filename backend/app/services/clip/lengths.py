"""How long clips may be.

`clip_seconds` on a project (or for live recordings, SEGMENT_CLIP_SECONDS) is read as:

- 0, "Auto": as long as the moment needs, 15-60 s. The cut starts on the setup and ends when
  the payoff (and the reaction to it) is over, so a viewer gets the whole story.
- 30 or less, "Up to N s": short clips, N/3 to N s.
- 31 to 60, "30 s - 1 min": N/2 to N s.
- 61 to 90: N/2 to N s.
- More, up to 180 ("2-3 min" is 180): 2N/3 to N s, long-form clips that still fit YouTube
  Shorts (3 min max) and TikTok.

`target` is the window the moment detectors scan with; the producer then picks each cut's
exact length inside [min_s, max_s] by what's said.
"""
from __future__ import annotations

from dataclasses import dataclass

AUTO = 0
MIN_CLIP_S = 6.0
MAX_CLIP_S = 180.0


@dataclass(frozen=True)
class LengthRule:
    target: float  # detector window, seconds
    min_s: float
    max_s: float
    auto: bool = False

    def describe(self) -> str:
        if self.auto:
            return f"as long as the moment needs: {self.min_s:.0f}-{self.max_s:.0f}s"
        return f"{self.min_s:.0f}-{self.max_s:.0f}s"


def length_rule(clip_seconds: int | float | None) -> LengthRule:
    s = float(clip_seconds or 0)
    if s <= 0:
        return LengthRule(target=30, min_s=15, max_s=60, auto=True)
    s = min(MAX_CLIP_S, max(10.0, s))
    if s <= 30:
        return LengthRule(target=round(s * 2 / 3), min_s=max(MIN_CLIP_S, round(s / 3)), max_s=s)
    if s <= 90:
        return LengthRule(target=round(s * 3 / 4), min_s=round(s / 2), max_s=s)
    return LengthRule(target=round(s * 5 / 6), min_s=round(s * 2 / 3), max_s=s)
