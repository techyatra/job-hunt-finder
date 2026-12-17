from scrapers import base


class FakeResponse:
    def __init__(self, status, text="", headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers = {}
        self.calls = 0

    def get(self, url, headers=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


def test_retry_after_seconds_is_capped_and_parsed():
    assert base.retry_after_seconds(FakeResponse(429, headers={"Retry-After": "7"})) == 7
    assert base.retry_after_seconds(FakeResponse(429, headers={"Retry-After": "9999"})) == base.MAX_RATE_LIMIT_WAIT_SECONDS
    assert base.retry_after_seconds(FakeResponse(429)) == base.DEFAULT_RATE_LIMIT_WAIT_SECONDS
    assert base.retry_after_seconds(FakeResponse(429, headers={"Retry-After": "garbage"})) == base.DEFAULT_RATE_LIMIT_WAIT_SECONDS


def test_fetch_html_waits_and_retries_once_on_429(monkeypatch):
    sleeps = []
    monkeypatch.setattr(base, "polite_delay", lambda *a, **k: None)
    monkeypatch.setattr(base.time, "sleep", lambda s: sleeps.append(s))
    session = FakeSession([FakeResponse(429, headers={"Retry-After": "3"}), FakeResponse(200, "<html>ok</html>")])
    assert base.fetch_html("https://example.com", session=session) == "<html>ok</html>"
    assert session.calls == 2
    assert sleeps == [3]
