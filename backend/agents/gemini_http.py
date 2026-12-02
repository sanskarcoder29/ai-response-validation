"""Bounded retry handling for transient Gemini HTTP failures."""

import random
import time

import requests

MAX_ATTEMPTS = 2
INITIAL_BACKOFF_SECONDS = 3.0
RETRYABLE_STATUS_CODES = {408, 500, 502, 503, 504}


def _backoff(attempt):
    delay = INITIAL_BACKOFF_SECONDS * (2 ** (attempt - 1))
    time.sleep(delay + random.uniform(0.0, 0.5))


def post_with_retries(url, *, headers, json, timeout):
    """Make a Gemini POST with at most one safe transient retry.

    HTTP 429, authentication errors and other non-transient responses
    are returned immediately for the calling agent to handle.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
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
