# coding=utf-8
"""End-to-end tests over real HTTP against a local stub of the Kraken.io API.

No API keys or internet access needed.
"""

import io
import json
import os
import socket
import unittest

from krakenio import (
    AuthenticationError,
    KrakenAPIError,
    KrakenConnectionError,
    KrakenTimeoutError,
    ServerError,
    ValidationError,
)
from tests.support.base import TEST_IMAGE, StubServerTestCase
from tests.support.stub_server import API_KEY, API_SECRET, ORIGINAL_IMAGE


class UrlIntegrationTest(StubServerTestCase):
    def test_optimize_and_download(self):
        client = self.client()
        result = client.url("https://example.com/images/header.jpg", lossy=True)

        self.assertIs(result["success"], True)
        self.assertEqual(result["file_name"], "header.jpg")
        self.assertEqual(result["original_size"], len(ORIGINAL_IMAGE))
        self.assertEqual(result["saved_bytes"], result["original_size"] - result["kraked_size"])

        request = self.server.last
        self.assertEqual((request.method, request.path), ("POST", "/v1/url"))
        self.assertEqual(request.headers["content-type"], "application/json")
        self.assertTrue(request.headers["user-agent"].startswith("kraken-python/"))
        self.assertEqual(
            request.json,
            {
                "auth": {"api_key": API_KEY, "api_secret": API_SECRET},
                "url": "https://example.com/images/header.jpg",
                "lossy": True,
                "wait": True,
            },
        )

        content = client.download(result)
        self.assertEqual(len(content), result["kraked_size"])
        self.assertEqual(content, ORIGINAL_IMAGE[: len(content)])

    def test_callback_mode_returns_an_id(self):
        result = self.client().url("https://example.com/a.jpg", callback_url="https://me.example/hook", json=True)
        self.assertEqual(list(result), ["id"])
        self.assertEqual(len(result["id"]), 32)

    def test_image_sets(self):
        resize = [
            {"id": "small", "strategy": "exact", "width": 100, "height": 75},
            {"id": 2, "strategy": "square", "size": 50},
        ]
        result = self.client().url("https://example.com/a.png", resize=resize)
        self.assertEqual(sorted(result["results"]), ["2", "small"])
        self.assertEqual(self.server.last.json["resize"], resize)

    def test_too_many_image_sets(self):
        resize = [{"id": i, "strategy": "none"} for i in range(11)]
        with self.assertRaisesRegex(ValidationError, "maximum of ten"):
            self.client().url("https://example.com/a.png", resize=resize)

    def test_sandbox(self):
        self.client(sandbox=True).url("https://example.com/a.jpg")
        self.assertIs(self.server.last.json["dev"], True)

    def test_wrong_api_key(self):
        with self.assertRaises(AuthenticationError) as caught:
            self.client(api_key="wrong").url("https://example.com/a.jpg")
        self.assertEqual(caught.exception.status_code, 401)
        self.assertIn("API Key", caught.exception.message)

    def test_wrong_api_secret_without_raising(self):
        result = self.client(api_secret="wrong", raise_errors=False).url("https://example.com/a.jpg")
        self.assertEqual(
            result, {"success": False, "message": "API secret does not match the API key", "status_code": 401}
        )

    def test_missing_wait_and_callback(self):
        with self.assertRaisesRegex(ValidationError, "callback_url or wait flags"):
            self.client().url("https://example.com/a.jpg", wait=False)


class UploadIntegrationTest(StubServerTestCase):
    def test_upload_path_is_sent_as_multipart(self):
        with open(TEST_IMAGE, "rb") as image:
            original = image.read()
        result = self.client().upload(TEST_IMAGE, {"lossy": True, "quality": 80})

        self.assertIs(result["success"], True)
        self.assertEqual(result["original_size"], len(original))
        request = self.server.last
        self.assertEqual(request.path, "/v1/upload")
        self.assertIn("multipart/form-data", request.headers["content-type"])
        self.assertEqual(request.files["file"], ("test.jpg", "image/jpeg", original))
        self.assertEqual(
            json.loads(request.fields["data"]),
            {"auth": {"api_key": API_KEY, "api_secret": API_SECRET}, "lossy": True, "quality": 80, "wait": True},
        )

    def test_upload_stream_and_download_to_file(self):
        client = self.client()
        result = client.upload(io.BytesIO(b"GIF89a" * 100), filename="anim.gif")
        self.assertEqual(self.server.last.files["file"], ("anim.gif", "image/gif", b"GIF89a" * 100))

        target = os.path.join(self.make_tempdir(), "anim.min.gif")
        self.assertEqual(client.download(result, target), target)
        with open(target, "rb") as written:
            self.assertEqual(written.read(), (b"GIF89a" * 100)[:300])

    def test_upload_retry_sends_the_whole_file_again(self):
        self.server.enqueue(503, "<html>Service Unavailable</html>")
        result = self.client(max_retries=1, retry_backoff=0).upload(bytearray(b"x" * 5000), filename="a.png")
        self.assertIs(result["success"], True)
        self.assertEqual([len(r.files["file"][2]) for r in self.server.requests], [5000, 5000])
        self.assertEqual(self.sleeps, [0])


class UserStatusIntegrationTest(StubServerTestCase):
    def test_user_status(self):
        status = self.client().user_status()
        self.assertEqual(status["plan_name"], "Enterprise")
        self.assertEqual(status["quota_used"] + status["quota_remaining"], status["quota_total"])
        self.assertEqual(self.server.last.path, "/user_status")
        self.assertEqual(self.server.last.json, {"auth": {"api_key": API_KEY, "api_secret": API_SECRET}})

    def test_user_status_with_wrong_credentials(self):
        # Like the real API: 404 "User not found", not 401
        with self.assertRaises(KrakenAPIError) as caught:
            self.client(api_secret="wrong").user_status()
        self.assertEqual((caught.exception.status_code, caught.exception.message), (404, "User not found"))


class FailureIntegrationTest(StubServerTestCase):
    def test_html_bad_gateway(self):
        self.server.enqueue(502, "<html><h1>502 Bad Gateway</h1></html>", {"Content-Type": "text/html"})
        with self.assertRaises(ServerError) as caught:
            self.client().url("https://example.com/a.jpg")
        self.assertEqual(caught.exception.status_code, 502)
        self.assertIn("502 Bad Gateway", caught.exception.message)

    def test_rate_limit_is_retried_after_retry_after(self):
        self.server.enqueue(429, {"success": False, "message": "Too many requests"}, {"Retry-After": "0"})
        result = self.client(max_retries=2).url("https://example.com/a.jpg")
        self.assertIs(result["success"], True)
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(self.sleeps, [0.0])

    def test_read_timeout(self):
        self.server.enqueue(200, {"success": True}, delay=1.0)
        with self.assertRaises(KrakenTimeoutError):
            self.client(timeout=0.2, max_retries=3).url("https://example.com/a.jpg")
        self.assertEqual(len(self.server.requests), 1)

    def test_connection_refused(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()  # nothing listens on this port now
        client = self.client(base_url="http://127.0.0.1:{0}".format(port), max_retries=1)
        with self.assertRaises(KrakenConnectionError):
            client.user_status()
        self.assertEqual(self.sleeps, [1.0])

    def test_expired_download(self):
        with self.assertRaises(KrakenAPIError) as caught:
            self.client().download(self.server.base_url + "/dl/0123abcd/gone.jpg")
        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
