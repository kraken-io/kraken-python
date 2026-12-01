# coding=utf-8
"""Unit tests for krakenio.Client. No network: requests go to a FakeSession."""

import errno
import io
import json
import logging
import os
import platform
import unittest

import requests

import krakenio
from krakenio import (
    DEFAULT_TIMEOUT,
    AccountSuspendedError,
    AuthenticationError,
    BadRequestError,
    Client,
    FileTooLargeError,
    KrakenAPIError,
    KrakenConnectionError,
    KrakenError,
    KrakenResponseError,
    KrakenTimeoutError,
    PaymentRequiredError,
    RateLimitError,
    ServerError,
    UnsupportedMediaTypeError,
    ValidationError,
)
from tests.support.base import PY2, TEST_IMAGE, EnvironGuard, TestCase
from tests.support.fakes import FakeSession, make_response

try:
    import pathlib
except ImportError:  # pragma: no cover (Python 2)
    pathlib = None

OK = {"success": True, "kraked_url": "https://dl.kraken.io/abc/file.jpg"}


def ok(body=None, **kwargs):
    return make_response(200, OK if body is None else body, **kwargs)


class InitTest(TestCase):
    def test_requires_api_key(self):
        with EnvironGuard(KRAKEN_API_KEY=None, KRAKEN_API_SECRET=None):
            with self.assertRaisesRegex(ValueError, "API Key"):
                Client(api_key=None, api_secret="secret")
            with self.assertRaisesRegex(ValueError, "API Key"):
                Client(api_key="", api_secret="secret")

    def test_requires_api_secret(self):
        with EnvironGuard(KRAKEN_API_KEY=None, KRAKEN_API_SECRET=None):
            with self.assertRaisesRegex(ValueError, "API Secret"):
                Client(api_key="key", api_secret=None)

    def test_reads_credentials_from_environment(self):
        with EnvironGuard(KRAKEN_API_KEY="env-key", KRAKEN_API_SECRET="env-secret"):
            client = Client()
        self.assertEqual(client.api_key, "env-key")
        self.assertEqual(client.api_secret, "env-secret")

    def test_explicit_credentials_win_over_environment(self):
        with EnvironGuard(KRAKEN_API_KEY="env-key", KRAKEN_API_SECRET="env-secret"):
            client = Client("key", "secret")
        self.assertEqual(client.auth, {"auth": {"api_key": "key", "api_secret": "secret"}})

    def test_rejects_negative_retries(self):
        with self.assertRaises(ValueError):
            Client("key", "secret", max_retries=-1)

    def test_defaults(self):
        client = Client("key", "secret")
        self.assertEqual(client.timeout, DEFAULT_TIMEOUT)
        self.assertEqual(client.api_base_url, "https://api.kraken.io/")
        self.assertEqual(client.api_v1_url, "https://api.kraken.io/v1/")
        self.assertFalse(client.sandbox)
        self.assertEqual(client.max_retries, 0)
        self.assertTrue(client.raise_errors)

    def test_base_url_is_normalized(self):
        client = Client("key", "secret", base_url="http://localhost:8080///")
        self.assertEqual(client.api_base_url, "http://localhost:8080/")
        self.assertEqual(client.api_v1_url, "http://localhost:8080/v1/")

    def test_default_user_agent(self):
        user_agent = Client("key", "secret").headers["User-Agent"]
        self.assertTrue(user_agent.startswith("kraken-python/" + krakenio.__version__ + " "))
        self.assertIn("Python/" + platform.python_version(), user_agent)
        self.assertIn("requests/" + requests.__version__, user_agent)

    def test_custom_user_agent(self):
        client, session = self.make_client(ok(), user_agent="my-app/1.0")
        client.url("https://example.com/a.jpg")
        self.assertEqual(session.last.headers["User-Agent"], "my-app/1.0")

    def test_version_is_exported(self):
        from krakenio.version import __version__

        self.assertEqual(krakenio.__version__, __version__)
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+")


class UrlTest(TestCase):
    def test_posts_json_with_auth_and_url(self):
        client, session = self.make_client(ok())
        result = client.url("https://example.com/a.jpg", {"wait": True, "lossy": True})

        self.assertEqual(result, OK)
        call = session.last
        self.assertEqual(call.method, "POST")
        self.assertEqual(call.url, "https://api.kraken.io/v1/url")
        self.assertEqual(call.headers["Content-Type"], "application/json")
        self.assertEqual(call.timeout, DEFAULT_TIMEOUT)
        self.assertEqual(
            call.json,
            {
                "url": "https://example.com/a.jpg",
                "wait": True,
                "lossy": True,
                "auth": {"api_key": "key", "api_secret": "secret"},
            },
        )

    def test_keyword_options_are_merged_and_win(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/a.jpg", {"lossy": False, "quality": 80}, lossy=True, resize={"width": 10})
        body = session.last.json
        self.assertEqual(body["lossy"], True)
        self.assertEqual(body["quality"], 80)
        self.assertEqual(body["resize"], {"width": 10})

    def test_params_are_not_modified(self):
        client, _ = self.make_client(ok())
        params = {"lossy": True}
        client.url("https://example.com/a.jpg", params)
        self.assertEqual(params, {"lossy": True})

    def test_wait_defaults_to_true(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/a.jpg")
        self.assertIs(session.last.json["wait"], True)

    def test_wait_is_not_added_with_callback_url(self):
        client, session = self.make_client(ok({"id": "18fede37"}))
        result = client.url("https://example.com/a.jpg", callback_url="https://me.example/cb", json=True)
        self.assertEqual(result, {"id": "18fede37"})
        self.assertNotIn("wait", session.last.json)
        self.assertIs(session.last.json["json"], True)

    def test_explicit_wait_false_is_kept(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/a.jpg", wait=False)
        self.assertIs(session.last.json["wait"], False)

    def test_sandbox_sends_dev_flag(self):
        client, session = self.make_client(ok(), ok(), sandbox=True)
        client.url("https://example.com/a.jpg")
        self.assertIs(session.last.json["dev"], True)
        client.url("https://example.com/a.jpg", dev=False)
        self.assertIs(session.last.json["dev"], False)

    def test_no_dev_flag_by_default(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/a.jpg")
        self.assertNotIn("dev", session.last.json)

    def test_auth_cannot_be_overridden_by_options(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/a.jpg", {"auth": {"api_key": "other"}})
        self.assertEqual(session.last.json["auth"], {"api_key": "key", "api_secret": "secret"})

    def test_rejects_invalid_urls(self):
        client, session = self.make_client()
        for value in (None, "", 123):
            with self.assertRaises(ValueError):
                client.url(value, {"wait": True})
        self.assertEqual(session.calls, [])

    def test_rejects_params_that_are_not_a_dict(self):
        client, _ = self.make_client()
        with self.assertRaisesRegex(TypeError, "params must be a dict"):
            client.url("https://example.com/a.jpg", ["wait"])

    def test_keyword_arguments_like_0_2(self):
        client, session = self.make_client(ok())
        client.url(image_url="https://example.com/a.jpg", params={"wait": True})
        self.assertEqual(session.last.json["url"], "https://example.com/a.jpg")

    def test_custom_timeout(self):
        client, session = self.make_client(ok(), timeout=5)
        client.url("https://example.com/a.jpg")
        self.assertEqual(session.last.timeout, 5)


class UploadTest(TestCase):
    def read_test_image(self):
        with open(TEST_IMAGE, "rb") as image:
            return image.read()

    def test_upload_from_path(self):
        client, session = self.make_client(ok())
        result = client.upload(TEST_IMAGE, {"lossy": True})

        self.assertEqual(result, OK)
        call = session.last
        self.assertEqual(call.url, "https://api.kraken.io/v1/upload")
        self.assertNotIn("Content-Type", call.headers)  # requests sets the multipart boundary
        self.assertIn("User-Agent", call.headers)
        self.assertEqual(call.json, {"lossy": True, "wait": True, "auth": {"api_key": "key", "api_secret": "secret"}})
        self.assertEqual(call.files["file"], ("test.jpg", self.read_test_image(), "image/jpeg"))

    def test_upload_closes_the_file_it_opened(self):
        client, session = self.make_client(ok())
        client.upload(TEST_IMAGE)
        handle = session.last.kwargs["files"]["file"][1]
        self.assertTrue(handle.closed)

    @unittest.skipIf(pathlib is None, "pathlib is not available")
    def test_upload_from_pathlib_path(self):
        client, session = self.make_client(ok())
        client.upload(pathlib.Path(TEST_IMAGE))
        self.assertEqual(session.last.files["file"][0], "test.jpg")

    def test_upload_with_file_path_keyword_like_0_2(self):
        client, session = self.make_client(ok())
        client.upload(file_path=TEST_IMAGE, params={"wait": True})
        self.assertEqual(session.last.files["file"][0], "test.jpg")
        self.assertNotIn("file_path", session.last.json)

    @unittest.skipIf(PY2, "on Python 2 a str is a path, pass a bytearray instead")
    def test_upload_from_bytes(self):
        client, session = self.make_client(ok())
        client.upload(b"\x89PNG data")
        self.assertEqual(session.last.files["file"], ("image", b"\x89PNG data", "application/octet-stream"))

    def test_upload_from_bytearray_with_filename(self):
        client, session = self.make_client(ok())
        client.upload(bytearray(b"\x89PNG data"), filename="logo.png")
        self.assertEqual(session.last.files["file"], ("logo.png", b"\x89PNG data", "image/png"))

    def test_upload_from_open_file_keeps_it_open(self):
        client, session = self.make_client(ok())
        with open(TEST_IMAGE, "rb") as image:
            client.upload(image)
            self.assertFalse(image.closed)
        self.assertEqual(session.last.files["file"], ("test.jpg", self.read_test_image(), "image/jpeg"))

    def test_upload_from_bytesio_without_name(self):
        client, session = self.make_client(ok())
        client.upload(io.BytesIO(b"GIF89a"), filename="anim.gif")
        self.assertEqual(session.last.files["file"], ("anim.gif", b"GIF89a", "image/gif"))

    def test_upload_from_bytesio_with_name_attribute(self):
        client, session = self.make_client(ok())
        stream = io.BytesIO(b"data")
        stream.name = "/some/dir/photo.webp"
        client.upload(stream)
        self.assertEqual(session.last.files["file"][0], "photo.webp")

    def test_upload_starts_at_the_current_stream_position(self):
        client, session = self.make_client(ok())
        stream = io.BytesIO(b"skip|content")
        stream.seek(5)
        client.upload(stream)
        self.assertEqual(session.last.files["file"][1], b"content")

    def test_upload_bytesio_like_0_2(self):
        client, session = self.make_client(ok())
        client.upload_bytesio(io.BytesIO(b"data"), {"wait": True})
        self.assertEqual(session.last.files["file"], ("image", b"data", "application/octet-stream"))

    def test_upload_bytesio_rejects_non_streams(self):
        client, _ = self.make_client()
        for value in (None, TEST_IMAGE):
            with self.assertRaises(ValueError):
                client.upload_bytesio(value, {"wait": True})

    def test_upload_rejects_missing_file_argument(self):
        client, _ = self.make_client()
        with self.assertRaises(ValueError):
            client.upload()
        with self.assertRaises(ValueError):
            client.upload("")

    def test_upload_reports_missing_file(self):
        client, session = self.make_client()
        missing = os.path.join(self.make_tempdir(), "missing.jpg")
        with self.assertRaises(IOError) as caught:
            client.upload(missing)
        self.assertEqual(caught.exception.errno, errno.ENOENT)
        self.assertEqual(caught.exception.filename, missing)
        self.assertEqual(session.calls, [])

    def test_upload_rejects_unsupported_types(self):
        client, _ = self.make_client()
        with self.assertRaisesRegex(TypeError, "got int"):
            client.upload(42)

    def test_upload_rejects_a_directory(self):
        client, _ = self.make_client()
        with self.assertRaises(IOError):
            client.upload(self.make_tempdir())


class UserStatusTest(TestCase):
    def test_posts_only_the_credentials(self):
        status = {"success": True, "active": True, "plan_name": "Enterprise", "quota_total": 10}
        client, session = self.make_client(ok(status), sandbox=True)
        self.assertEqual(client.user_status(), status)
        self.assertEqual(session.last.url, "https://api.kraken.io/user_status")
        self.assertEqual(session.last.json, {"auth": {"api_key": "key", "api_secret": "secret"}})


class ErrorHandlingTest(TestCase):
    def assert_api_error(self, status, error_class, message="Something went wrong"):
        body = {"success": False, "message": message}
        client, _ = self.make_client(make_response(status, body))
        with self.assertRaises(error_class) as caught:
            client.url("https://example.com/a.jpg")
        error = caught.exception
        self.assertIsInstance(error, KrakenAPIError)
        self.assertIsInstance(error, KrakenError)
        self.assertIsInstance(error, requests.HTTPError)  # 0.2.x compatibility
        self.assertEqual(error.status_code, status)
        self.assertEqual(error.message, message)
        self.assertEqual(str(error), message)
        self.assertEqual(error.data, body)
        self.assertEqual(error.response.status_code, status)
        return error

    def test_status_codes_map_to_exceptions(self):
        cases = [
            (400, BadRequestError),
            (401, AuthenticationError),
            (402, PaymentRequiredError),
            (403, AccountSuspendedError),
            (413, FileTooLargeError),
            (415, UnsupportedMediaTypeError),
            (422, ValidationError),
            (429, RateLimitError),
            (500, ServerError),
            (503, ServerError),
            (404, KrakenAPIError),
        ]
        for status, error_class in cases:
            error = self.assert_api_error(status, error_class)
            self.assertIs(type(error), error_class)

    def test_success_false_with_status_200_raises(self):
        self.assert_api_error(200, KrakenAPIError, "Image could not be optimized")

    def test_error_key_is_used_as_message(self):
        client, _ = self.make_client(make_response(400, {"success": False, "error": "Bad thing"}))
        with self.assertRaisesRegex(BadRequestError, "^Bad thing$"):
            client.url("https://example.com/a.jpg")

    def test_html_error_page_reports_status_and_body(self):
        page = "<html>\n<body>  502 Bad Gateway </body></html>"
        client, _ = self.make_client(make_response(502, page, reason="Bad Gateway"))
        with self.assertRaises(ServerError) as caught:
            client.url("https://example.com/a.jpg")
        self.assertEqual(
            caught.exception.message, "Kraken.io API error (HTTP 502): <html> <body> 502 Bad Gateway </body></html>"
        )
        self.assertIsNone(caught.exception.data)

    def test_long_error_body_is_truncated(self):
        client, _ = self.make_client(make_response(500, "x" * 1000))
        with self.assertRaises(ServerError) as caught:
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(caught.exception.message), len("Kraken.io API error (HTTP 500): ") + 200)

    def test_empty_error_body_uses_reason(self):
        client, _ = self.make_client(make_response(500, None, reason="Internal Server Error"))
        with self.assertRaisesRegex(ServerError, r"^Kraken.io API error \(HTTP 500 Internal Server Error\)$"):
            client.url("https://example.com/a.jpg")

    def test_json_error_without_message(self):
        client, _ = self.make_client(make_response(403, {"success": False}))
        with self.assertRaisesRegex(AccountSuspendedError, r"^Kraken.io API error \(HTTP 403\)$"):
            client.url("https://example.com/a.jpg")

    def test_non_json_success_response(self):
        client, _ = self.make_client(make_response(200, "<html>maintenance</html>"))
        with self.assertRaises(KrakenResponseError) as caught:
            client.url("https://example.com/a.jpg")
        self.assertIsInstance(caught.exception, ValueError)  # 0.2.x raised a JSON ValueError
        self.assertIn("HTTP 200", str(caught.exception))
        self.assertIn("<html>maintenance</html>", str(caught.exception))

    def test_empty_success_response(self):
        client, _ = self.make_client(make_response(200, None))
        with self.assertRaisesRegex(KrakenResponseError, r"\(empty body\)"):
            client.user_status()

    def test_json_that_is_not_an_object(self):
        client, _ = self.make_client(make_response(200, [1, 2]))
        with self.assertRaises(KrakenResponseError):
            client.url("https://example.com/a.jpg")

    def test_connection_error(self):
        client, _ = self.make_client(requests.ConnectionError("refused"))
        with self.assertRaises(KrakenConnectionError) as caught:
            client.url("https://example.com/a.jpg")
        self.assertIsInstance(caught.exception, requests.ConnectionError)
        self.assertIn("https://api.kraken.io/v1/url", str(caught.exception))
        self.assertIn("refused", str(caught.exception))
        self.assertIsNone(caught.exception.status_code)

    def test_read_timeout(self):
        client, _ = self.make_client(requests.ReadTimeout("too slow"))
        with self.assertRaises(KrakenTimeoutError) as caught:
            client.url("https://example.com/a.jpg")
        self.assertIsInstance(caught.exception, requests.Timeout)

    def test_errors_are_not_printed(self):
        # 0.2.x printed errors to stderr; now they only go to the logger
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        logger = logging.getLogger("krakenio")
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        self.addCleanup(logger.removeHandler, handler)
        self.addCleanup(logger.setLevel, logging.NOTSET)

        client, _ = self.make_client(make_response(401, {"success": False, "message": "Unknown API Key"}))
        with self.assertRaises(AuthenticationError):
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(records), 1)
        self.assertIn("Unknown API Key", records[0].getMessage())
        self.assertNotIn("secret", records[0].getMessage())


class RaiseErrorsFalseTest(TestCase):
    def test_api_error_is_returned_as_dict(self):
        body = {"success": False, "message": "File type not supported"}
        client, _ = self.make_client(make_response(415, body), raise_errors=False)
        result = client.upload(io.BytesIO(b"data"))
        self.assertEqual(result, {"success": False, "message": "File type not supported", "status_code": 415})

    def test_network_error_is_returned_as_dict(self):
        client, _ = self.make_client(requests.ConnectionError("refused"), raise_errors=False)
        result = client.user_status()
        self.assertIs(result["success"], False)
        self.assertIn("refused", result["message"])
        self.assertNotIn("status_code", result)

    def test_success_is_returned_unchanged(self):
        client, _ = self.make_client(ok(), raise_errors=False)
        self.assertEqual(client.url("https://example.com/a.jpg"), OK)

    def test_usage_errors_are_still_raised(self):
        client, _ = self.make_client(raise_errors=False)
        with self.assertRaises(ValueError):
            client.url("")


class RetryTest(TestCase):
    def test_no_retries_by_default(self):
        client, session = self.make_client(make_response(503, {"success": False, "message": "busy"}))
        with self.assertRaises(ServerError):
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(self.sleeps, [])

    def test_retries_server_errors_with_exponential_backoff(self):
        client, session = self.make_client(
            make_response(500, {"success": False, "message": "oops"}),
            make_response(502, "<html>Bad Gateway</html>"),
            ok(),
            max_retries=3,
        )
        self.assertEqual(client.url("https://example.com/a.jpg"), OK)
        self.assertEqual(len(session.calls), 3)
        self.assertEqual(self.sleeps, [1.0, 2.0])

    def test_custom_backoff(self):
        client, _ = self.make_client(make_response(504), make_response(504), ok(), max_retries=2, retry_backoff=0.25)
        client.url("https://example.com/a.jpg")
        self.assertEqual(self.sleeps, [0.25, 0.5])

    def test_retry_after_header_wins(self):
        client, _ = self.make_client(
            make_response(429, {"success": False, "message": "slow down"}, headers={"Retry-After": "7"}),
            make_response(429, None, headers={"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}),
            make_response(429, None, headers={"Retry-After": "-3"}),
            ok(),
            max_retries=3,
        )
        client.url("https://example.com/a.jpg")
        self.assertEqual(self.sleeps, [7.0, 2.0, 0.0])

    def test_gives_up_after_max_retries(self):
        busy = {"success": False, "message": "busy"}
        client, session = self.make_client(*[make_response(503, busy) for _ in range(3)], max_retries=2)
        with self.assertRaisesRegex(ServerError, "busy"):
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(session.calls), 3)

    def test_client_errors_are_not_retried(self):
        client, session = self.make_client(make_response(422, {"success": False, "message": "no"}), max_retries=3)
        with self.assertRaises(ValidationError):
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(session.calls), 1)

    def test_retries_connection_errors(self):
        client, session = self.make_client(requests.ConnectionError("reset"), ok(), max_retries=1)
        self.assertEqual(client.user_status(), OK)
        self.assertEqual(len(session.calls), 2)

    def test_connection_error_after_retries(self):
        client, _ = self.make_client(requests.ConnectionError("a"), requests.ConnectionError("b"), max_retries=1)
        with self.assertRaisesRegex(KrakenConnectionError, "b"):
            client.user_status()

    def test_retries_connect_timeouts(self):
        client, session = self.make_client(requests.ConnectTimeout("connect"), ok(), max_retries=1)
        self.assertEqual(client.user_status(), OK)
        self.assertEqual(len(session.calls), 2)

    def test_connect_timeout_without_retries(self):
        client, _ = self.make_client(requests.ConnectTimeout("connect"))
        with self.assertRaisesRegex(KrakenTimeoutError, "Timed out connecting"):
            client.user_status()

    def test_read_timeouts_are_never_retried(self):
        # The API may still be optimizing (and charging for) the image
        client, session = self.make_client(requests.ReadTimeout("read"), ok(), max_retries=3)
        with self.assertRaisesRegex(KrakenTimeoutError, "Timed out waiting"):
            client.url("https://example.com/a.jpg")
        self.assertEqual(len(session.calls), 1)

    def test_path_upload_is_sent_complete_on_every_attempt(self):
        client, session = self.make_client(make_response(503), ok(), max_retries=1)
        client.upload(TEST_IMAGE)
        first, second = session.calls
        self.assertEqual(first.files, second.files)
        self.assertGreater(len(second.files["file"][1]), 0)

    def test_stream_upload_is_rewound_on_every_attempt(self):
        client, session = self.make_client(make_response(503), ok(), max_retries=1)
        stream = io.BytesIO(b"ab|payload")
        stream.seek(3)
        client.upload(stream)
        self.assertEqual([call.files["file"][1] for call in session.calls], [b"payload", b"payload"])

    def test_unseekable_stream_is_not_retried(self):
        class Unseekable(object):
            def __init__(self):
                self.inner = io.BytesIO(b"payload")

            def read(self, *args):
                return self.inner.read(*args)

            def tell(self):
                raise IOError("not seekable")

        client, session = self.make_client(make_response(503), ok(), max_retries=3)
        with self.assertRaises(ServerError):
            client.upload(Unseekable())
        self.assertEqual(len(session.calls), 1)

    def test_retries_are_logged(self):
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        logging.getLogger("krakenio").addHandler(handler)
        self.addCleanup(logging.getLogger("krakenio").removeHandler, handler)

        client, _ = self.make_client(make_response(503), ok(), max_retries=1)
        client.url("https://example.com/a.jpg")
        warnings = [r for r in records if r.levelno == logging.WARNING]
        self.assertEqual(len(warnings), 1)
        self.assertIn("retry 1 of 1", warnings[0].getMessage())


class DownloadTest(TestCase):
    URL = "https://dl.kraken.io/abc/file.jpg"

    def image(self, content=b"optimized image"):
        return make_response(200, content, url=self.URL)

    def test_returns_bytes_without_destination(self):
        client, session = self.make_client(self.image())
        self.assertEqual(client.download(self.URL), b"optimized image")
        call = session.last
        self.assertEqual((call.method, call.url), ("GET", self.URL))
        self.assertIs(call.kwargs["stream"], True)
        self.assertEqual(call.timeout, DEFAULT_TIMEOUT)
        self.assertIn("User-Agent", call.headers)

    def test_accepts_a_result_dict(self):
        client, session = self.make_client(self.image())
        client.download({"success": True, "kraked_url": self.URL})
        self.assertEqual(session.last.url, self.URL)

    def test_writes_to_a_path(self):
        client, _ = self.make_client(self.image())
        directory = self.make_tempdir()
        target = os.path.join(directory, "out.jpg")
        self.assertEqual(client.download(self.URL, target), target)
        with open(target, "rb") as written:
            self.assertEqual(written.read(), b"optimized image")
        self.assertEqual(os.listdir(directory), ["out.jpg"])

    def test_replaces_an_existing_file(self):
        client, _ = self.make_client(self.image(b"new"))
        target = os.path.join(self.make_tempdir(), "out.jpg")
        with open(target, "wb") as existing:
            existing.write(b"old content")
        client.download(self.URL, target)
        with open(target, "rb") as written:
            self.assertEqual(written.read(), b"new")

    @unittest.skipIf(pathlib is None, "pathlib is not available")
    def test_writes_to_a_pathlib_path(self):
        client, _ = self.make_client(self.image())
        target = pathlib.Path(self.make_tempdir()) / "out.jpg"
        self.assertEqual(client.download(self.URL, target), str(target))
        self.assertEqual(target.read_bytes(), b"optimized image")

    def test_writes_to_a_file_object(self):
        client, _ = self.make_client(self.image())
        buffer = io.BytesIO()
        self.assertIs(client.download(self.URL, buffer), buffer)
        self.assertEqual(buffer.getvalue(), b"optimized image")

    def test_failed_write_keeps_the_old_file(self):
        def broken_iter_content(chunk_size):
            yield b"partial"
            raise IOError("connection lost")

        response = self.image()
        response.iter_content = broken_iter_content
        client, _ = self.make_client(response)
        directory = self.make_tempdir()
        target = os.path.join(directory, "out.jpg")
        with open(target, "wb") as existing:
            existing.write(b"old content")

        with self.assertRaisesRegex(IOError, "connection lost"):
            client.download(self.URL, target)
        with open(target, "rb") as kept:
            self.assertEqual(kept.read(), b"old content")
        self.assertEqual(os.listdir(directory), ["out.jpg"])

    def test_expired_url(self):
        client, _ = self.make_client(make_response(404, "<html>Not Found</html>", url=self.URL))
        with self.assertRaises(KrakenAPIError) as caught:
            client.download(self.URL)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertIn("one hour", caught.exception.message)

    def test_expired_url_without_raising(self):
        client, _ = self.make_client(make_response(404, None, url=self.URL), raise_errors=False)
        result = client.download(self.URL)
        self.assertIs(result["success"], False)
        self.assertEqual(result["status_code"], 404)

    def test_server_error_is_retried(self):
        client, session = self.make_client(make_response(503), self.image(), max_retries=1)
        self.assertEqual(client.download(self.URL), b"optimized image")
        self.assertEqual(len(session.calls), 2)

    def test_callback_response_explains_where_to_download(self):
        client, session = self.make_client()
        with self.assertRaisesRegex(ValueError, "callback URL"):
            client.download({"id": "18fede37617a787649c3f60b9f1f280d"})
        self.assertEqual(session.calls, [])

    def test_rejects_invalid_input(self):
        client, session = self.make_client()
        for value in (None, "", {}, {"success": False}, 42):
            with self.assertRaises(ValueError):
                client.download(value)
        self.assertEqual(session.calls, [])


class SessionTest(TestCase):
    def test_creates_one_session_lazily(self):
        client = Client("key", "secret")
        self.assertIsNone(client._session)
        session = client.session
        self.assertIsInstance(session, requests.Session)
        self.assertIs(client.session, session)
        client.close()
        self.assertIsNone(client._session)
        client.close()  # closing twice is fine

    def test_context_manager_closes_own_session(self):
        with Client("key", "secret") as client:
            session = client.session
            session.close = lambda: setattr(session, "was_closed", True)
        self.assertTrue(session.was_closed)

    def test_given_session_is_not_closed(self):
        session = FakeSession()
        with Client("key", "secret", session=session) as client:
            self.assertIs(client.session, session)
        self.assertFalse(session.closed)


class PublicApiTest(TestCase):
    def test_exports(self):
        for name in krakenio.__all__:
            self.assertTrue(hasattr(krakenio, name), name)

    def test_request_is_valid_json(self):
        client, session = self.make_client(ok())
        client.url("https://example.com/ü.jpg", {"wait": True})
        json.loads(session.last.kwargs["data"])


if __name__ == "__main__":
    unittest.main()
