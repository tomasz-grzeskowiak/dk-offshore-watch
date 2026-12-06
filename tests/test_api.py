"""Offline tests of the HTTP client: no network, fake answers shaped like the real ones."""

import pytest
import requests

from dkoffshore import api


class FakeResponse:
    def __init__(self, status, payload=None, text="", headers=None):
        self.status_code = status
        self._payload = payload or {}
        self.text = text
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        answer = self.responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def quiet(**kwargs):
    return {"sleep": lambda s: None, "log": lambda m: None, **kwargs}


def test_get_json_passes_params_and_returns_body():
    session = FakeSession([FakeResponse(200, {"hourly": {"wave_height": [0.5]}})])
    out = api.get_json("https://example.test/v1/marine", {"latitude": 55.5}, **quiet(session=session))
    assert out == {"hourly": {"wave_height": [0.5]}}
    assert session.calls == [("https://example.test/v1/marine", {"latitude": 55.5})]


def test_waits_as_asked_and_retries_on_429():
    waits = []
    session = FakeSession([
        FakeResponse(429, text="Too many requests. Try again in 7 seconds."),
        FakeResponse(200, {"ok": True}),
    ])
    out = api.get_json("u", session=session, sleep=waits.append, pause=0, log=lambda m: None)
    assert out == {"ok": True}
    assert waits == [7]


def test_retry_after_header_wins():
    waits = []
    session = FakeSession([FakeResponse(503, headers={"Retry-After": "3"}), FakeResponse(200, {})])
    api.get_json("u", session=session, sleep=waits.append, pause=0, log=lambda m: None)
    assert waits == [3]


def test_retries_network_errors_then_succeeds():
    session = FakeSession([requests.ConnectionError("down"), FakeResponse(200, {"ok": 1})])
    assert api.get_json("u", **quiet(session=session)) == {"ok": 1}


def test_gives_up_after_max_attempts():
    session = FakeSession([FakeResponse(500)] * 3)
    with pytest.raises(api.ApiError, match="3 attempts"):
        api.get_json("u", **quiet(session=session, max_attempts=3))


def test_client_error_fails_at_once():
    session = FakeSession([FakeResponse(400, text="bad parameter")])
    with pytest.raises(api.ApiError, match="HTTP 400"):
        api.get_json("u", **quiet(session=session))
    assert len(session.calls) == 1
