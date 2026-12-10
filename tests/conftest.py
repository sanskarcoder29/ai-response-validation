"""Shared pytest fixtures for fast, fully offline automated tests."""

import pytest

from backend.agents import gemini_http


@pytest.fixture(autouse=True)
def disable_real_request_spacing_for_mocked_tests(request, monkeypatch):
    """Skip production request pacing when tests replace HTTP with fakes.

    The dedicated test_gemini_http_pacing.py module is excluded so its tests
    continue to verify the five-second pacing policy itself. Other automated
    judge tests use mocked HTTP responses; waiting five real seconds between
    fake calls adds no coverage and needlessly slows the regression suite.
    """
    if request.path.name != "test_gemini_http_pacing.py":
        monkeypatch.setattr(gemini_http, "_pace_request", lambda: None)
