"""One lock per clip, for the slow steps that write its transcript and AI context.

A hand-cut studio clip is transcribed and titled in the background after the cut returns; if
the user asked for burned captions, the burn request arrives at the same time. Both take this
lock, so the burn waits for (and reuses) that transcript instead of transcribing the clip twice
and racing it to write the row.
"""
from __future__ import annotations

import threading

_guard = threading.Lock()
_locks: dict[int, threading.RLock] = {}


def clip_lock(clip_id: int) -> threading.RLock:
    """Re-entrant, so a step holding it can call another step that takes it."""
    with _guard:
        return _locks.setdefault(clip_id, threading.RLock())
