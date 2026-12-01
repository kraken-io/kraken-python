# coding=utf-8
"""Tests against the real Kraken.io API.

Skipped unless ``KRAKEN_LIVE=1``. Credentials come from ``KRAKEN_API_KEY``
and ``KRAKEN_API_SECRET``, or from a ``.env`` file in the project root.

Optimization requests use sandbox mode (``"dev": true``): the API validates
them fully but does not optimize the image or charge the quota. Set
``KRAKEN_LIVE_FULL=1`` as well to run one real optimization (charged) and
download its result.
"""

import os
import unittest

from krakenio import AuthenticationError, Client, KrakenAPIError, ValidationError
from krakenio._compat import string_types
from tests.support.base import TEST_IMAGE, TestCase
from tests.support.env import load_dotenv

LIVE = os.environ.get("KRAKEN_LIVE") == "1"
if LIVE:  # pragma: no cover
    load_dotenv()
HAS_CREDENTIALS = bool(os.environ.get("KRAKEN_API_KEY") and os.environ.get("KRAKEN_API_SECRET"))
FULL = os.environ.get("KRAKEN_LIVE_FULL") == "1"
# CI sets this so missing secrets fail the job instead of skipping every test
REQUIRED = os.environ.get("KRAKEN_LIVE_REQUIRED") == "1"
IMAGE_URL = "https://assets.kraken.io/assets/images/index-results/05-original.jpg"


@unittest.skipUnless(LIVE and REQUIRED, "only checked when KRAKEN_LIVE_REQUIRED=1")
class LiveCredentialsTest(TestCase):  # pragma: no cover
    def test_credentials_are_set(self):
        self.assertTrue(HAS_CREDENTIALS, "KRAKEN_API_KEY and KRAKEN_API_SECRET must be set")


@unittest.skipUnless(LIVE, "set KRAKEN_LIVE=1 to run tests against the real API")
@unittest.skipUnless(HAS_CREDENTIALS, "KRAKEN_API_KEY and KRAKEN_API_SECRET are not set")
class LiveApiTest(TestCase):  # pragma: no cover
    def setUp(self):
        super(LiveApiTest, self).setUp()
        self.client = Client(sandbox=True, max_retries=2)
        self.addCleanup(self.client.close)

    def assert_optimization_result(self, result):
        self.assertIs(result["success"], True, result)
        for key, expected_type in (
            ("file_name", str),
            ("original_size", int),
            ("kraked_size", int),
            ("saved_bytes", int),
            ("kraked_url", str),
        ):
            self.assertIn(key, result)
            if expected_type is str:
                self.assertIsInstance(result[key], string_types, key)
            else:
                self.assertIsInstance(result[key], expected_type, key)

    def test_user_status(self):
        status = self.client.user_status()
        self.assertIs(status["success"], True)
        for key in ("active", "plan_name", "quota_total", "quota_used", "quota_remaining"):
            self.assertIn(key, status)
        for key in ("quota_total", "quota_used", "quota_remaining"):
            self.assertIsInstance(status[key], int)

    def test_url_in_sandbox(self):
        self.assert_optimization_result(self.client.url(IMAGE_URL, lossy=True))

    def test_upload_in_sandbox(self):
        result = self.client.upload(TEST_IMAGE, lossy=True, resize={"width": 200, "strategy": "landscape"})
        self.assert_optimization_result(result)
        self.assertEqual(result["file_name"], "test.jpg")

    def test_image_sets_in_sandbox(self):
        result = self.client.upload(
            TEST_IMAGE,
            resize=[
                {"id": "small", "strategy": "landscape", "width": 100},
                {"id": "square", "strategy": "square", "size": 64},
            ],
        )
        self.assertIs(result["success"], True, result)
        # In sandbox mode `results` is a list, not a dict keyed by id
        self.assertEqual(len(result["results"]), 2)

    def test_sandbox_answers_callback_requests_right_away(self):
        # Sandbox mode ignores callback_url and returns the result right away
        result = self.client.url(IMAGE_URL, callback_url="https://example.com/kraken-callback", json=True)
        self.assertTrue("id" in result or result.get("success") is True, result)

    def test_missing_wait_and_callback(self):
        with self.assertRaises(ValidationError) as caught:
            self.client.url(IMAGE_URL, wait=False)
        self.assertEqual(caught.exception.status_code, 422)

    def test_wrong_credentials(self):
        # Rejected before any optimization, so nothing is charged. Sandbox
        # mode does not check credentials, so it is off here.
        client = Client("wrong-key", "wrong-secret")
        self.addCleanup(client.close)
        with self.assertRaises(AuthenticationError) as caught:
            client.url(IMAGE_URL)
        self.assertEqual(caught.exception.status_code, 401)
        with self.assertRaises(AuthenticationError):
            client.upload(TEST_IMAGE)

    def test_wrong_credentials_on_user_status(self):
        # user_status answers 404 "User not found" instead of 401
        client = Client("wrong-key", "wrong-secret")
        self.addCleanup(client.close)
        with self.assertRaises(KrakenAPIError) as caught:
            client.user_status()
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.message, "User not found")

    def test_missing_image(self):
        # Not in sandbox mode (sandbox does not fetch the URL). The API rejects
        # the request before optimizing, so nothing is charged.
        client = Client()
        self.addCleanup(client.close)
        with self.assertRaises(ValidationError) as caught:
            client.url("https://assets.kraken.io/assets/images/index-results/does-not-exist.jpg")
        self.assertEqual(caught.exception.status_code, 422)

    @unittest.skipUnless(FULL, "set KRAKEN_LIVE_FULL=1 to run a real (charged) optimization")
    def test_real_optimization_and_download(self):
        client = Client(max_retries=2)
        self.addCleanup(client.close)
        result = client.url(IMAGE_URL, lossy=True)
        self.assert_optimization_result(result)
        target = os.path.join(self.make_tempdir(), "optimized.jpg")
        client.download(result, target)
        self.assertEqual(os.path.getsize(target), result["kraked_size"])


if __name__ == "__main__":
    unittest.main()
