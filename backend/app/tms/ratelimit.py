import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable


class RateLimiter:
    """Sliding-window limiter for one API key.

    Background work (polling the NDR feed) gets a smaller share of the window, so
    a long sync cannot block write-backs for a customer who is chatting now.
    """

    def __init__(
        self,
        limit: int = 28,
        background_limit: int = 20,
        window: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        if not 0 < background_limit <= limit:
            raise ValueError("background_limit must be between 1 and limit")
        self._limit = limit
        self._background_limit = background_limit
        self._window = window
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[float] = deque()
        self._paused_until = 0.0

    async def acquire(self, background: bool = False) -> None:
        limit = self._background_limit if background else self._limit
        # There is no await between the check and the append, so two coroutines
        # cannot take the same slot.
        while (wait := self._wait_time(limit)) > 0:
            await self._sleep(wait)
        self._sent.append(self._clock())

    def pause(self, seconds: float) -> None:
        """Hold every caller back, used when the TMS answers 429."""
        self._paused_until = max(self._paused_until, self._clock() + seconds)

    def _wait_time(self, limit: int) -> float:
        now = self._clock()
        while self._sent and self._sent[0] <= now - self._window:
            self._sent.popleft()
        wait = self._paused_until - now
        if len(self._sent) >= limit:
            wait = max(wait, self._sent[-limit] + self._window - now)
        return wait


_limiters: dict[str, RateLimiter] = {}


def limiter_for(api_key: str) -> RateLimiter:
    """Return the one limiter for this key.

    The TMS counts requests per key, so every client using a key must share it.
    """
    return _limiters.setdefault(api_key, RateLimiter())
