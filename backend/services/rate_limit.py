"""Fixed-window rate limiter: Redis when configured, per-process memory otherwise."""

import logging
import threading
import time

import redis

from config import get_settings
from utils.errors import AppError

log = logging.getLogger("govasset.ratelimit")


class RateLimiter:
    def __init__(self, redis_url: str | None):
        self._redis = redis.Redis.from_url(redis_url, socket_timeout=1) if redis_url else None
        self._memory: dict[str, tuple[int, int]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, window: int = 60) -> int:
        bucket = int(time.time() // window)
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                name = f"rl:{key}:{bucket}"
                pipe.incr(name)
                pipe.expire(name, window * 2)
                return pipe.execute()[0]
            except redis.RedisError:
                log.error("Redis unavailable; using in-process rate limiting")
        with self._lock:
            if len(self._memory) > 10_000:
                self._memory = {k: v for k, v in self._memory.items() if v[0] == bucket}
            previous, count = self._memory.get(key, (bucket, 0))
            count = count + 1 if previous == bucket else 1
            self._memory[key] = (bucket, count)
            return count

    def check(self, key: str, limit: int, window: int = 60) -> None:
        if self.hit(key, window) > limit:
            raise AppError(
                429, "rate_limited", "Too many requests, try again later", {"Retry-After": str(window)}
            )

    def reset(self) -> None:
        with self._lock:
            self._memory.clear()


limiter = RateLimiter(get_settings().redis_url)
