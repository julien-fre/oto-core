"""When a Sellsy call is retried, and how long it waits — no I/O here.

Sellsy counts requests per second, minute, day and month for each Sellsy account, on
every integration of that account together, and answers 429 as soon as one window
reaches zero. A call can therefore meet a 429 on its very first request. The
remaining quotas come back in `X-Quota-Remaining-By-{Second,Minute,Day,Month}`; a
`Retry-After` is not documented, but is honoured when present.

- **429**, any method (the request was not processed): `Retry-After` if given; else
  the window that is exhausted decides — second → about one second, minute → until
  the next minute boundary, day or month → no retry at all (hours away), the call
  fails at once with the window named; else exponential backoff with jitter.
- **502 / 503 / 504** on an idempotent request only (GET, HEAD, OPTIONS, PUT, DELETE,
  or a POST the caller marks as a read, like `/search`): exponential backoff with
  jitter. A creating POST is never replayed on a 5xx: it may have been applied.
- Bounded twice: a number of attempts per request, and a total wait shared by every
  request of the client (one client serves one tool call, which may walk pages).
  A wait that would overrun the remaining budget is not started: the call fails now,
  with `retry_after` saying how long to wait.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

from ..common.errors import UpstreamHTTPError

QUOTA_HEADERS = (("second", "X-Quota-Remaining-By-Second"),
                 ("minute", "X-Quota-Remaining-By-Minute"),
                 ("day", "X-Quota-Remaining-By-Day"),
                 ("month", "X-Quota-Remaining-By-Month"))

IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})
RETRYABLE_5XX = frozenset({502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    #: Attempts per request, the first one included.
    max_attempts: int = 4
    #: Seconds of waiting allowed over the whole life of a client.
    max_total_wait: float = 30.0
    #: Backoff: base * 2**(attempt-1), capped, plus up to `jitter` of it at random.
    base_delay: float = 0.5
    max_delay: float = 8.0
    jitter: float = 0.5
    #: Margin added past a second or minute boundary (clock skew with Sellsy).
    boundary_margin: float = 0.25


NO_RETRY = RetryPolicy(max_attempts=1, max_total_wait=0.0)


class SellsyQuotaExhausted(UpstreamHTTPError):
    """A 429 that was not (or no longer) retried. `window` = the exhausted quota
    (`second`, `minute`, `day`, `month`) or `None` when Sellsy did not say;
    `retry_after` = seconds to wait before a new attempt can succeed, when known."""

    def __init__(self, *args: Any, window: Optional[str] = None, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.window = window


def read_quota(headers: Mapping[str, Any]) -> Dict[str, int]:
    """`{window: remaining}` for the quota headers present and numeric."""
    out: Dict[str, int] = {}
    for unit, header in QUOTA_HEADERS:
        raw = str((headers or {}).get(header, "")).strip()
        if raw.lstrip("-").isdigit():
            out[unit] = int(raw)
    return out


def exhausted_window(quota: Mapping[str, int]) -> Optional[str]:
    """The LONGEST exhausted window — the one that decides how long to wait."""
    for unit in ("month", "day", "minute", "second"):
        if unit in quota and quota[unit] <= 0:
            return unit
    return None


def backoff(policy: RetryPolicy, attempt: int, rand: float) -> float:
    """Exponential delay before retry number `attempt` (1-based), `rand` in [0, 1)."""
    delay = min(policy.max_delay, policy.base_delay * (2 ** (attempt - 1)))
    return delay + delay * policy.jitter * rand


@dataclass(frozen=True)
class Decision:
    wait: Optional[float]          # seconds to sleep, or None = do not retry
    window: Optional[str] = None   # exhausted quota window, on a 429
    retry_after: Optional[float] = None  # what to tell the caller if we stop


def decide(*, status: int, method: str, idempotent: Optional[bool], attempt: int,
           headers: Mapping[str, Any], retry_after: Optional[float], now: float,
           budget_left: float, policy: RetryPolicy, rand: float) -> Decision:
    """Retry or not after response number `attempt` (1-based) of one request."""
    if status == 429:
        window = exhausted_window(read_quota(headers))
        if retry_after is not None:
            wait = retry_after
        elif window in ("day", "month"):
            return Decision(None, window, None)
        elif window == "minute":
            wait = (60.0 - (now % 60.0)) + policy.boundary_margin
        elif window == "second":
            wait = (1.0 - (now % 1.0)) + policy.boundary_margin
        else:
            wait = backoff(policy, attempt, rand)
        if attempt >= policy.max_attempts or wait > budget_left:
            return Decision(None, window, wait)
        return Decision(wait, window, wait)
    if status in RETRYABLE_5XX:
        safe = idempotent if idempotent is not None else method.upper() in IDEMPOTENT_METHODS
        if not safe or attempt >= policy.max_attempts:
            return Decision(None)
        wait = backoff(policy, attempt, rand)
        return Decision(wait if wait <= budget_left else None)
    return Decision(None)
