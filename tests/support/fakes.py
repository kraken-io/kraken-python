# coding=utf-8
"""In-memory stand-ins for ``requests.Session`` used by the unit tests."""

import io
import json

import requests


def make_response(status=200, body=None, headers=None, reason=None, url="https://api.kraken.io/v1/url"):
    """Build a real ``requests.Response`` without any network.

    ``body`` may be a dict/list (sent as JSON), ``bytes`` or text.
    """
    response = requests.Response()
    response.status_code = status
    response.reason = reason
    response.url = url
    response.headers.update(headers or {})
    if isinstance(body, (dict, list)):
        content = json.dumps(body).encode("utf-8")
        response.headers.setdefault("Content-Type", "application/json")
    elif body is None:
        content = b""
    elif isinstance(body, bytes):
        content = body
    else:
        content = body.encode("utf-8")
    response._content = content
    response._content_consumed = True  # iter_content() then reads _content
    response.raw = io.BytesIO(content)
    response.encoding = "utf-8"
    return response


class Call(object):
    """One recorded call to the fake session."""

    def __init__(self, method, url, kwargs):
        self.method = method
        self.url = url
        self.kwargs = kwargs
        self.headers = kwargs.get("headers") or {}
        self.timeout = kwargs.get("timeout")
        self.files = None
        if kwargs.get("files"):
            # Read the file parts now: path uploads are closed afterwards
            self.files = {}
            for field, (filename, body, content_type) in kwargs["files"].items():
                data = body if isinstance(body, bytes) else body.read()
                self.files[field] = (filename, data, content_type)

    @property
    def json(self):
        """Decoded JSON request body (for JSON posts and the upload ``data`` field)."""
        data = self.kwargs.get("data")
        if isinstance(data, dict):
            data = data["data"]
        return json.loads(data)


class FakeSession(object):
    """Replays queued responses or exceptions and records every call."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.closed = False

    def queue(self, *outcomes):
        self.outcomes.extend(outcomes)

    def _next(self, method, url, kwargs):
        self.calls.append(Call(method, url, kwargs))
        if not self.outcomes:
            raise AssertionError("Unexpected request: {0} {1}".format(method, url))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def post(self, url, **kwargs):
        return self._next("POST", url, kwargs)

    def get(self, url, **kwargs):
        return self._next("GET", url, kwargs)

    def close(self):
        self.closed = True

    @property
    def last(self):
        return self.calls[-1]
