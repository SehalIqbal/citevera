"""
ResearchFlow Server — In-Memory Session Store
LRU-based session storage for the last N research sessions.
No persistence — sessions are lost on server restart.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import List, Optional

from .config import settings
from .state import SessionRecord


class SessionStore:
    """Thread-safe, in-memory LRU session store."""

    def __init__(self, max_sessions: int | None = None):
        self._max = max_sessions or settings.MAX_SESSIONS
        self._store: OrderedDict[str, SessionRecord] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, record: SessionRecord) -> None:
        """Add or update a session record. Evicts oldest if at capacity."""
        with self._lock:
            if record.session_id in self._store:
                self._store.move_to_end(record.session_id)
            self._store[record.session_id] = record
            while len(self._store) > self._max:
                self._store.popitem(last=False)

    def get(self, session_id: str) -> Optional[SessionRecord]:
        """Retrieve a session by ID."""
        with self._lock:
            record = self._store.get(session_id)
            if record:
                self._store.move_to_end(session_id)
            return record

    def list_recent(self, limit: int = 10) -> List[SessionRecord]:
        """Return the most recent sessions (newest first)."""
        with self._lock:
            items = list(self._store.values())
            items.reverse()
            return items[:limit]

    def __len__(self) -> int:
        return len(self._store)


# Singleton instance
session_store = SessionStore()
