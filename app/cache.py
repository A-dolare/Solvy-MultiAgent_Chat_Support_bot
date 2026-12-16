"""Bounded cache utility. Chat caching is disabled to isolate visitors."""
from collections import OrderedDict
import hashlib
import time

class ResponseCache:
    def __init__(self, ttl_seconds: int = 300, max_entries: int = 128):
        if ttl_seconds <= 0 or max_entries <= 0:
            raise ValueError("Cache limits must be positive")
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._cache = OrderedDict()
        self._hits = self._misses = 0

    def _make_key(self, query: str) -> str:
        return hashlib.sha256(query.encode("utf-8")).hexdigest()

    def _expire(self):
        now = time.monotonic()
        for key in list(self._cache):
            if self._cache[key][0] <= now:
                del self._cache[key]

    def get(self, query: str) -> str | None:
        self._expire()
        key = self._make_key(query)
        if key not in self._cache:
            self._misses += 1
            return None
        self._hits += 1
        self._cache.move_to_end(key)
        return self._cache[key][1]

    def set(self, query: str, response: str) -> None:
        self._expire()
        key = self._make_key(query)
        self._cache[key] = (time.monotonic() + self.ttl, response)
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)

    @property
    def stats(self) -> dict:
        self._expire()
        total = self._hits + self._misses
        return {"hits": self._hits, "misses": self._misses,
                "hit_rate": f"{self._hits / total if total else 0:.1%}",
                "cached_entries": len(self._cache)}
