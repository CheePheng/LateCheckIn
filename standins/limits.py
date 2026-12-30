"""Counts requests in a sliding window, the way both real services describe it."""

import time
from collections import defaultdict, deque
from collections.abc import Callable


class Window:
    def __init__(self, allowed: int, seconds: float, clock: Callable[[], float] = time.time) -> None:
        self.allowed, self.seconds, self.clock = allowed, seconds, clock
        self.seen: dict[str, deque[float]] = defaultdict(deque)

    def take(self, who: str) -> tuple[bool, int, float]:
        """Was there room? How much is left? When will there be room again (a Unix time)?"""
        now, seen = self.clock(), self.seen[who]
        while seen and seen[0] <= now - self.seconds:
            seen.popleft()
        if len(seen) >= self.allowed:
            return False, 0, seen[0] + self.seconds
        seen.append(now)
        return True, self.allowed - len(seen), seen[0] + self.seconds
