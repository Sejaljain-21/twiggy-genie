"""Rate limits, counted in memory. That is right for one process; several would share the counters in Redis."""

import time
from collections import defaultdict, deque
from math import ceil

from twiggy.domain.errors import Refusal


class RateLimit:
    def __init__(self, what: str, most: int, per_seconds: int) -> None:
        self.what, self.most, self.per_seconds = what, most, per_seconds
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str) -> None:
        now = time.monotonic()
        if len(self._hits) > 10_000:
            self._forget_quiet_keys(now)
        hits = self._hits[key]
        while hits and hits[0] <= now - self.per_seconds:
            hits.popleft()
        if len(hits) >= self.most:
            wait = int(hits[0] + self.per_seconds - now) + 1
            when = f"{wait} seconds" if wait <= 120 else f"{ceil(wait / 60)} minutes"
            raise Refusal("RATE_LIMITED", f"Too many {self.what}. Try again in {when}.", retry_after_seconds=wait)
        hits.append(now)

    def _forget_quiet_keys(self, now: float) -> None:
        quiet = [key for key, hits in self._hits.items() if not hits or hits[-1] <= now - self.per_seconds]
        for key in quiet:
            del self._hits[key]
