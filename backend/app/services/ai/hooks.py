"""Hooks: the lines that stop the scroll.

A short clip carries three kinds of hook:

- text hook: words on screen for the first seconds ("He thinks it's a prank..."). Viewers
  decide in about two seconds, mostly with the sound off.
- caption hook: the post's caption (TikTok calls it the description, YouTube the title), the
  line under the video. Written to make people watch to the end, comment or share.
- verbal hook: the first thing said. The producer starts the cut on it where it can.

HOOK_TYPES is the library: the formats that keep working on short-form video, each with when it
fits and examples. The context engine gives the model this list and asks it to pick one type
and write both hooks for the clip; without a model, `fallback_hooks` fills a template that fits
the moment. Examples of real fast-rising titles in the niche are added when the trends
collector has some (official YouTube Data API; nothing is scraped, so nothing gets blocked).
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

logger = logging.getLogger("cliphive.hooks")


@dataclass(frozen=True)
class HookType:
    id: str
    label: str
    fits: str  # when to use it, for the model
    examples: tuple[str, ...]  # text hooks
    templates: tuple[str, ...]  # fallback text hooks: {who}, {topic}


HOOK_TYPES: tuple[HookType, ...] = (
    HookType("story", "Story setup", "a situation builds to a twist or punchline",
             ("He thinks it's a prank...", "She had no idea what was coming", "It started as a normal drive-thru order"),
             ("{who} had no idea what was coming", "This started so normal...")),
    HookType("wait_for_it", "Wait for it", "the payoff lands at the end and is worth waiting for",
             ("Wait for it...", "Watch till the end 😭", "The ending though"),
             ("Wait for it...", "Watch till the end 😭")),
    HookType("reaction", "Reaction", "someone's face or response is the best part",
             ("His reaction 😭", "The way she looked at him", "Bro's face said everything"),
             ("{who}'s reaction 😭", "The way {who} reacted")),
    HookType("pov", "POV", "the viewer can picture themselves in the scene",
             ("POV: you're the worker at 10:56", "POV: your teammate says 'trust me'"),
             ("POV: you're in {who}'s chat right now", "POV: you're watching this live")),
    HookType("quote", "Quote", "one line said in the clip is shocking, funny or quotable on its own",
             ('"I am absolutely..."', '"Bro said WHAT"'),
             ('"{line}"',)),
    HookType("disbelief", "Disbelief", "something unbelievable happens: a crazy play, luck, a wild statement",
             ("I can't believe he did this", "Nobody saw this coming", "This shouldn't be possible"),
             ("Nobody saw this coming", "{who} actually did this")),
    HookType("fail", "Fail", "a plan goes wrong, a self-own, a funny mistake",
             ("This went horribly wrong", "He really thought this would work 💀", "Instant regret"),
             ("This went horribly wrong 💀", "{who} really thought this would work")),
    HookType("hot_take", "Hot take", "a strong opinion, rant or controversial claim",
             ("He said what everyone was thinking", "This take is going to start a war"),
             ("{who} said what everyone was thinking", "This take is wild")),
    HookType("question", "Question", "a choice or opinion the viewer will want to answer in the comments",
             ("Would you have done the same?", "Who was wrong here?", "Was he right?"),
             ("Would you have done the same?", "Who was wrong here?")),
    HookType("relatable", "Relatable", "an everyday feeling or situation most viewers share",
             ("When your friend says 'one more game'", "Every gamer at 3am"),
             ("When it's 'one more game' at 3am", "Every {topic} player ever")),
    HookType("stakes", "Stakes", "there's a challenge, a clutch, money or a lot on the line",
             ("1v4 with 1 HP...", "Last chance to win it all"),
             ("Everything was on the line", "One shot left...")),
    HookType("callout", "Callout", "it speaks to a group the viewer belongs to",
             ("Streamers be like", "{topic} players will understand"),
             ("{topic} players will understand", "Streamers be like")),
)

BY_ID = {h.id: h for h in HOOK_TYPES}

# Which formats suit each kind of moment (context_engine event_type), best first.
FOR_EVENT: dict[str, tuple[str, ...]] = {
    "fail": ("fail", "wait_for_it", "reaction"),
    "funny_fail": ("fail", "reaction", "wait_for_it"),
    "reaction": ("reaction", "quote", "wait_for_it"),
    "rant": ("hot_take", "quote", "question"),
    "discussion": ("quote", "hot_take", "question"),
    "chill_story": ("story", "wait_for_it", "relatable"),
    "tip": ("callout", "question", "relatable"),
    "tutorial_tip": ("callout", "question", "relatable"),
    "clutch": ("stakes", "disbelief", "wait_for_it"),
    "ace": ("disbelief", "stakes", "reaction"),
    "win": ("disbelief", "stakes", "reaction"),
}


def prompt_block() -> str:
    """The library as the model reads it."""
    lines = [f'- {h.id} ("{h.label}"): use when {h.fits}. e.g. ' + " | ".join(h.examples) for h in HOOK_TYPES]
    return "\n".join(lines)


def best_line(words: list[str], limit: int = 7) -> str:
    """A short quotable stretch: the first sentence, cut to `limit` words."""
    text = " ".join(words).strip()
    for stop in (". ", "? ", "! "):
        if stop in text:
            text = text.split(stop, 1)[0] + stop.strip()
            break
    return " ".join(text.split()[:limit]).strip(" ,")


def fallback_hooks(event_type: str, creator: str | None, topic: str | None, spoken: list[str], seed: int = 0) -> dict:
    """Hooks without a model: a format that suits the moment, filled from what we know."""
    order = FOR_EVENT.get(event_type) or ("wait_for_it", "reaction", "disbelief")
    hook = BY_ID[order[0]]
    line = best_line(spoken)
    if hook.id == "quote" and not line:
        hook = BY_ID[order[1] if len(order) > 1 else "wait_for_it"]
    rng = random.Random(seed)
    who = creator or "He"
    text = rng.choice(hook.templates).format(who=who, topic=topic or "Gaming", line=line)
    caption = f"{text} {'😭' if hook.id in ('reaction', 'fail') else '👀'}".strip()
    if hook.id == "quote":
        caption = f'{who} really said "{line}" 😭'
    return {"hook_type": hook.id, "text_hook": text[:80], "caption_hook": caption[:200]}


def viral_examples(db: Session, limit: int = 8, days: int = 21) -> list[str]:
    """Titles of the most-viewed recent Shorts the trends collector has seen: live examples of
    hooks that are working now. Empty when trend collection isn't set up."""
    try:
        from app.models.trend_data import TrendVideo, VideoMetricSnapshot

        since = datetime.now(UTC) - timedelta(days=days)
        views = func.max(VideoMetricSnapshot.views).label("views")
        rows = (
            db.query(TrendVideo.title, views)
            .join(VideoMetricSnapshot, VideoMetricSnapshot.video_id == TrendVideo.id)
            .filter(TrendVideo.short_confidence >= 0.5, TrendVideo.published_at >= since)
            .group_by(TrendVideo.id, TrendVideo.title)
            .order_by(views.desc())
            .limit(limit)
            .all()
        )
        return [r.title.strip() for r in rows if r.title and r.title.strip()]
    except Exception as err:  # trend tables missing or empty: the library alone still works
        logger.debug("No trend examples for hooks: %s", err)
        return []
