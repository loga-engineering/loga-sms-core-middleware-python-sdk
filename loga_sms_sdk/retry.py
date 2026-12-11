"""Retries on transient failures.

Connection failures where the request never left the client (refused, unresolved host, connect
timeout) are always retried. HTTP 502/503/504, read timeouts and resets are retried only when
replaying is safe: GET, token request, send with an Idempotency-Key, batch whose items carry their
own keys.
"""
import os
import random
import time
from dataclasses import dataclass
from typing import Callable, Optional, TypeVar

import requests
from urllib3.exceptions import NewConnectionError

T = TypeVar("T")

DEFAULT_MAX_RETRIES = 2
MAX_RETRY_AFTER_SECONDS = 10.0
RETRYABLE_STATUSES = frozenset({502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = DEFAULT_MAX_RETRIES
    initial_backoff: float = 0.5
    max_backoff: float = 5.0

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise ValueError(f"max_retries must be 0 or more, got: {self.max_retries}")

    def delay(self, retry: int, error: Exception) -> float:
        """Seconds to wait before retry number ``retry`` (1-based), or -1 when Retry-After is too long."""
        retry_after = _retry_after(error)
        if retry_after is not None:
            return -1 if retry_after > MAX_RETRY_AFTER_SECONDS else retry_after
        ceiling = min(self.max_backoff, self.initial_backoff * 2 ** min(retry - 1, 20))
        return random.uniform(ceiling / 2, ceiling)


def resolve_policy(max_retries: Optional[int]) -> RetryPolicy:
    if max_retries is not None:
        return RetryPolicy(max_retries=max_retries)
    raw = (os.getenv("LOGA_SMS_MAX_RETRIES") or "").strip()
    if not raw:
        return RetryPolicy()
    if not raw.isdigit():
        raise ValueError(f"LOGA_SMS_MAX_RETRIES must be 0 or a positive integer, got: {raw}")
    return RetryPolicy(max_retries=int(raw))


def is_retryable(error: Exception, replay_safe: bool) -> bool:
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else None
        return replay_safe and status in RETRYABLE_STATUSES
    if isinstance(error, requests.exceptions.SSLError):
        return False
    if _not_sent(error):
        return True
    return replay_safe and isinstance(error, (requests.ConnectionError, requests.Timeout,
                                              requests.exceptions.ChunkedEncodingError))


def call_with_retry(call: Callable[[], T], replay_safe: bool, policy: RetryPolicy,
                    sleep: Optional[Callable[[float], None]] = None) -> T:
    sleep = sleep or time.sleep
    retry = 1
    while True:
        try:
            return call()
        except Exception as error:
            if retry > policy.max_retries or not is_retryable(error, replay_safe):
                raise
            delay = policy.delay(retry, error)
            if delay < 0:
                raise
            sleep(delay)
            retry += 1


def _not_sent(error: Exception) -> bool:
    if isinstance(error, requests.exceptions.ConnectTimeout):
        return True
    if not isinstance(error, requests.ConnectionError):
        return False
    cause = error.args[0] if error.args else None
    reason = getattr(cause, "reason", cause)
    return isinstance(reason, NewConnectionError) or isinstance(cause, NewConnectionError)


def _retry_after(error: Exception) -> Optional[float]:
    response = getattr(error, "response", None)
    if response is None:
        return None
    raw = (response.headers.get("Retry-After") or "").strip()
    return float(raw) if raw.isdigit() else None
