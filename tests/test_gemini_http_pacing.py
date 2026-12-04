from backend.agents import gemini_http


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def reset_pacing_state():
    gemini_http._last_request_started = None


def test_first_request_is_not_delayed(monkeypatch):
    reset_pacing_state()
    now = [10.0]
    sleeps = []
    monkeypatch.setattr(gemini_http, "_monotonic", lambda: now[0])
    monkeypatch.setattr(gemini_http, "_sleep", lambda seconds: sleeps.append(seconds))
    monkeypatch.setattr(gemini_http.requests, "post", lambda *args, **kwargs: FakeResponse(200))

    result = gemini_http.post_with_retries("https://example.test", headers={}, json={}, timeout=1)

    assert result.status_code == 200
    assert sleeps == []


def test_subsequent_request_is_paced_to_five_seconds(monkeypatch):
    reset_pacing_state()
    now = [0.0]
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    monkeypatch.setattr(gemini_http, "_monotonic", lambda: now[0])
    monkeypatch.setattr(gemini_http, "_sleep", fake_sleep)
    monkeypatch.setattr(gemini_http.requests, "post", lambda *args, **kwargs: FakeResponse(200))

    gemini_http.post_with_retries("https://example.test", headers={}, json={}, timeout=1)
    gemini_http.post_with_retries("https://example.test", headers={}, json={}, timeout=1)

    assert sleeps == [5.0]
    assert now[0] == 5.0


def test_http_429_is_returned_without_retry(monkeypatch):
    reset_pacing_state()
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return FakeResponse(429)

    monkeypatch.setattr(gemini_http, "_monotonic", lambda: 0.0)
    monkeypatch.setattr(gemini_http, "_sleep", lambda seconds: None)
    monkeypatch.setattr(gemini_http.requests, "post", fake_post)

    result = gemini_http.post_with_retries("https://example.test", headers={}, json={}, timeout=1)

    assert result.status_code == 429
    assert len(calls) == 1


def test_transient_server_error_retries_once_and_keeps_request_pacing(monkeypatch):
    reset_pacing_state()
    now = [0.0]
    sleeps = []
    responses = iter([FakeResponse(503), FakeResponse(200)])

    def fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    monkeypatch.setattr(gemini_http, "_monotonic", lambda: now[0])
    monkeypatch.setattr(gemini_http, "_sleep", fake_sleep)
    monkeypatch.setattr(gemini_http.random, "uniform", lambda low, high: 0.0)
    monkeypatch.setattr(gemini_http.requests, "post", lambda *args, **kwargs: next(responses))

    result = gemini_http.post_with_retries("https://example.test", headers={}, json={}, timeout=1)

    assert result.status_code == 200
    # Three seconds of transient backoff, then two more seconds to preserve
    # the five-second minimum interval between outbound requests.
    assert sleeps == [3.0, 2.0]
    assert now[0] == 5.0
