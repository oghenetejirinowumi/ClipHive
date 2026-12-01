"""Swear words in burned captions and hooks: masked by default ("f**cking"), shown in full when
the creator turns masking off for a clip (context_json["censor"] = False).

Masking keeps the word readable and the joke intact: the first vowel becomes "**", the way
creators write it ("sh**t", "b**tch"). Only the captions change; the audio is untouched.
"""
from __future__ import annotations

import re

# Masked wherever they appear inside a word ("motherfucker", "bullshit", "bitches").
_ANYWHERE = ("fuck", "shit", "bitch", "cunt", "nigga", "nigger", "whore", "twat", "wank", "bastard", "slut", "faggot")
# Masked only as these whole words, so "class", "cockpit", "Dickens" and "Mississippi" are left alone.
_WHOLE = {
    "dick": r"dick(?:s|head|heads)?",
    "cock": r"cock(?:s|sucker|suckers)?",
    "ass": r"(?:dumb|jack|bad|smart|kick|fat|lazy|half)?ass(?:es|hole|holes|wipe)?",
    "piss": r"piss(?:ed|es|ing|y)?",
    "fag": r"fags?",
    "retard": r"retard(?:s|ed)?",
    "puss": r"puss(?:y|ies)",
}
_ANY_RE = re.compile("|".join(_ANYWHERE), re.IGNORECASE)
_WHOLE_RE = {root: re.compile(f"^{pattern}$") for root, pattern in _WHOLE.items()}
_VOWELS = "aeiouAEIOU"


def _mask(root: str) -> str:
    """'fuck' -> 'f**ck', 'shit' -> 'sh**t', 'ass' -> 'a**'."""
    if root[0] in _VOWELS:
        return root[0] + "**"
    for i, ch in enumerate(root[1:], start=1):
        if ch in _VOWELS:
            return root[:i] + "**" + root[i + 1:]
    return root[0] + "**" + root[2:]


def censor_word(token: str) -> str:
    """One caption token (may carry punctuation or caps): its swear part masked."""
    masked = _ANY_RE.sub(lambda m: _mask(m.group(0)), token)
    if masked != token:
        return masked
    letters = re.sub(r"[^a-z]", "", token.lower())
    for root, pattern in _WHOLE_RE.items():
        if letters and pattern.match(letters):
            at = token.lower().find(root)
            if at >= 0:
                return token[:at] + _mask(token[at:at + len(root)]) + token[at + len(root):]
    return token


def censor_text(text: str) -> str:
    return re.sub(r"\S+", lambda m: censor_word(m.group(0)), text or "")


def _as_dict(w) -> dict:
    return dict(w) if isinstance(w, dict) else w.model_dump()


def censor_words(words: list | None) -> list[dict]:
    """A transcript with each word's text masked; timings untouched."""
    out = []
    for w in words or []:
        item = _as_dict(w)
        item["word"] = censor_word(str(item.get("word", "")))
        out.append(item)
    return out


def has_swearing(words: list | None) -> bool:
    return any(censor_word(t) != t for t in (str(_as_dict(w).get("word", "")) for w in words or []))
