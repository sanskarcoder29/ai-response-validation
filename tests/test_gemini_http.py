from backend.agents import gemini_http


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def test_503_retries_once_then_succeeds(monkeypatch):
    responses = [FakeResponse(503), FakeResponse(200)]
    calls = []
    sleeps = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return responses.pop(0)

    monkeypatch.setattr(gemini_http.requests, "post", fake_post)
    monkeypatch.setattr(gemini_http, "_sleep", sleeps.append)
    monkeypatch.setattr(gemini_http, "_pace_request", lambda: None)
    monkeypatch.setattr(gemini_http.random, "uniform", lambda a, b: 0)

    result = gemini_http.post_with_retries(
        "https://example.invalid",
        headers={},
        json={},
        timeout=(10, 120),
    )

    assert result.status_code == 200
    assert len(calls) == 2
    assert sleeps == [3.0]


def test_429_is_not_retried(monkeypatch):
    calls = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return FakeResponse(429)

    monkeypatch.setattr(gemini_http.requests, "post", fake_post)

    result = gemini_http.post_with_retries(
        "https://example.invalid",
        headers={},
        json={},
        timeout=(10, 120),
    )

    assert result.status_code == 429
    assert len(calls) == 1


def test_timeout_retries_once(monkeypatch):
    calls = []
    sleeps = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise gemini_http.requests.Timeout("simulated timeout")
        return FakeResponse(200)

    monkeypatch.setattr(gemini_http.requests, "post", fake_post)
    monkeypatch.setattr(gemini_http, "_sleep", sleeps.append)
    monkeypatch.setattr(gemini_http, "_pace_request", lambda: None)
    monkeypatch.setattr(gemini_http.random, "uniform", lambda a, b: 0)

    result = gemini_http.post_with_retries(
        "https://example.invalid",
        headers={},
        json={},
        timeout=(10, 120),
    )

    assert result.status_code == 200
    assert len(calls) == 2
    assert sleeps == [3.0]


def test_503_returns_final_response_after_retry(monkeypatch):
    calls = []
    sleeps = []

    def fake_post(*args, **kwargs):
        calls.append(1)
        return FakeResponse(503)

    monkeypatch.setattr(gemini_http.requests, "post", fake_post)
    monkeypatch.setattr(gemini_http, "_sleep", sleeps.append)
    monkeypatch.setattr(gemini_http, "_pace_request", lambda: None)
    monkeypatch.setattr(gemini_http.random, "uniform", lambda a, b: 0)

    result = gemini_http.post_with_retries(
        "https://example.invalid",
        headers={},
        json={},
        timeout=(10, 120),
    )

    assert result.status_code == 503
    assert len(calls) == 2
    assert sleeps == [3.0]
