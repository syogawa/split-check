"""Cache & queue adapter with local inline stub default (QUEUE_BACKEND=inline)."""

from collections.abc import Awaitable, Callable
import inspect
from typing import Any

from app.config import settings


class QueueAndCacheService:
    """Локальная inline-заглушка для Redis / Celery / RQ воркеров."""

    def __init__(self) -> None:
        self._cache: dict[str, Any] = {}

    @property
    def backend(self) -> str:
        return settings.queue_backend.strip().lower()

    def set(self, key: str, value: Any) -> None:
        if self.backend == "inline":
            self._cache[key] = value
            return
        raise NotImplementedError(
            f"External Redis backend '{self.backend}' is not configured yet"
        )

    def get(self, key: str, default: Any = None) -> Any:
        if self.backend == "inline":
            return self._cache.get(key, default)
        raise NotImplementedError(
            f"External Redis backend '{self.backend}' is not configured yet"
        )

    async def enqueue(
        self,
        func: Callable[..., Any | Awaitable[Any]],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """В inline-режиме выполняет задачу сразу без внешнего воркера."""
        if self.backend == "inline":
            result = func(*args, **kwargs)
            if inspect.isawaitable(result):
                return await result
            return result
        raise NotImplementedError(
            f"External queue backend '{self.backend}' is not configured yet"
        )


redis_queue = QueueAndCacheService()
