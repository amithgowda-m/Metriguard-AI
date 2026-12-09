"""Process-wide OCR engine cache.

Model weights load once per process. Each engine is guarded by its own lock
because neither OCR backend is documented as thread-safe, while FastAPI runs
synchronous endpoints on a thread pool.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager

from ..core.config import get_settings

_engines: dict[str, object] = {}
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def engine_key(name: str | None) -> str:
    from ..perception.ocr_engine import available_engines

    key = (name or get_settings().ocr_engine or "custom").lower()
    return key if key in available_engines() else "custom"


@contextmanager
def ocr_engine(name: str | None = None):
    """Yield a ready engine, holding its lock for the duration of use."""
    from ..perception.ocr_engine import build_engine

    key = engine_key(name)
    with _guard:
        if key not in _engines:
            _engines[key] = build_engine(key)
            _locks[key] = threading.Lock()
        engine, lock = _engines[key], _locks[key]
    with lock:
        yield engine
