"""Bounded retry handling and request pacing for Gemini HTTP calls."""

import random
import threading
import time

import requests

MAX_ATTEMPTS = 2
INITIAL_BACKOFF_SECONDS = 3.0
RETRYABLE_STATUS_CODES = {408, 500, 502, 503, 504}

# Gemini 3.5 Flash Lite is configured for 15 requests per minute in the
# current project. A five-second minimum gap caps this process at 12 RPM,
# leaving headroom for timing variation. All three judges share this module.
MIN_REQUEST_INTERVAL_SECONDS = 5.0

_pacing_lock = threading.Lock()
_last_request_started = None

# Keep these aliases separately patchable in unit tests.
_monotonic = time.monotonic
_sleep = time.sleep


def _pace_request():
    """Ensure outbound Gemini requests from this process are at least 5s apart."""
    global _last_request_started

    with _pacing_lock:
        now = _monotonic()
        if _last_request_started is not None:
            wait_seconds = MIN_REQUEST_INTERVAL_SECONDS - (now - _last_request_started)
            if wait_seconds > 0:
                _sleep(wait_seconds)
                now = _monotonic()
        _last_request_started = now


def _backoff(attempt):
    delay = INITIAL_BACKOFF_SECONDS * (2 ** (attempt - 1))
    _sleep(delay + random.uniform(0.0, 0.5))


def post_with_retries(url, *, headers, json, timeout):
    """Make a paced Gemini POST with at most one safe transient retry.

    HTTP 429, authentication errors, and other non-transient responses are
    returned immediately for the calling agent to handle. In particular,
    the benchmark runner treats quota errors as a stop condition and saves
    its checkpoint instead of repeatedly retrying an exhausted quota.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            _pace_request()
            response = requests.post(
                url,
                headers=headers,
                json=json,
                timeout=timeout,
            )
        except (requests.Timeout, requests.ConnectionError):
            if attempt >= MAX_ATTEMPTS:
                raise
            _backoff(attempt)
            continue

        if (
            response.status_code not in RETRYABLE_STATUS_CODES
            or attempt >= MAX_ATTEMPTS
        ):
            return response

        _backoff(attempt)

    raise RuntimeError("Gemini request retry loop ended unexpectedly.")
