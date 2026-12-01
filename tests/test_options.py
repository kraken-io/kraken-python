# coding=utf-8
"""Every documented API option reaches the API unchanged, for URL requests
(JSON body) and uploads (multipart ``data`` field)."""

from __future__ import unicode_literals

import copy
import io
import json
import logging
import unittest

from krakenio import ValidationError
from tests.support.base import StubServerTestCase, TestCase
from tests.support.fakes import make_response
from tests.support.stub_server import API_KEY, API_SECRET

GCS_CREDENTIALS = {
    "type": "service_account",
    "project_id": "my-project",
    "private_key_id": "0123456789abcdef",
    "private_key": "fake-private-key\nwith-newlines\n",
    "client_email": "kraken@my-project.iam.gserviceaccount.com",
    "client_id": "123456789",
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
    "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/kraken",
}

OPTION_CASES = [
    ("lossy with quality", {"lossy": True, "quality": 75}),
    ("lossless", {"lossy": False}),
    ("resize exact", {"resize": {"width": 100, "height": 75, "strategy": "exact"}}),
    ("resize portrait", {"resize": {"height": 300, "strategy": "portrait"}}),
    ("resize landscape", {"resize": {"width": 300, "strategy": "landscape"}}),
    ("resize auto", {"resize": {"width": 300, "height": 200, "strategy": "auto"}}),
    ("resize fit", {"resize": {"width": 300, "height": 200, "strategy": "fit", "crop_mode": "ne"}}),
    (
        "resize crop",
        {"resize": {"width": 300, "height": 200, "strategy": "crop", "crop_mode": "c", "x": 10, "y": 20, "scale": 150}},
    ),
    ("resize square", {"resize": {"size": 64, "strategy": "square", "enhance": True}}),
    (
        "resize fill",
        {"resize": {"width": 300, "height": 200, "strategy": "fill", "background": "rgba(91, 126, 156, 0.7)"}},
    ),
    (
        "image set",
        {
            "lossy": True,
            "resize": [
                {"id": "small", "strategy": "landscape", "width": 320, "quality": 60},
                {"id": 2, "strategy": "square", "size": 100, "lossy": False},
                {"id": "original", "strategy": "none", "sampling_scheme": "4:4:4"},
            ],
        },
    ),
    ("convert to webp", {"lossy": True, "convert": {"format": "webp"}}),
    ("convert to avif", {"convert": {"format": "avif"}}),
    ("convert with background", {"convert": {"format": "jpeg", "background": "#f60", "keep_extension": True}}),
    ("deprecated webp flag", {"webp": True, "lossy": True}),
    ("metadata", {"preserve_meta": ["profile", "date", "copyright", "geotag", "orientation"]}),
    ("orientation", {"auto_orient": True}),
    ("chroma subsampling", {"lossy": True, "sampling_scheme": "4:2:2"}),
    ("pdf", {"level": "ebook", "quality": 60, "dpi": 150, "downsampleType": "bicubic"}),
    ("callback", {"callback_url": "https://example.com/kraken", "json": True}),
    (
        "s3",
        {
            "s3_store": {
                "key": "AKIAEXAMPLE",
                "secret": "s3-secret",
                "bucket": "assets",
                "region": "eu-central-1",
                "path": "images/header.jpg",
                "acl": "private",
                "metadata": {"Owner": "Çağrı Öztürk"},
                "headers": {"Cache-Control": "max-age=2592000"},
                "tags": {"tag1": "my-first-tag", "tag2": "my-second-tag"},
            }
        },
    ),
    (
        "gcs",
        {
            "gcs_store": {
                "bucket": "assets",
                "path": "images/header.jpg",
                "acl": "publicRead",
                "metadata": {"source": "kraken"},
                "credentials": GCS_CREDENTIALS,
            }
        },
    ),
    (
        "azure",
        {
            "azure_store": {
                "account": "myaccount",
                "key": "azure-key==",
                "container": "images",
                "path": "header.jpg",
                "metadata": {"author": "kraken"},
                "headers": {"Content-Type": "image/jpeg", "Cache-Control": "public, max-age=31536000"},
            }
        },
    ),
    (
        "rackspace",
        {"cf_store": {"user": "rackuser", "key": "rack-key", "container": "images", "region": "lon", "ssl": True}},
    ),
    (
        "softlayer",
        {
            "sl_store": {
                "user": "sluser",
                "key": "sl-key",
                "container": "images",
                "region": "ams01",
                "path": "header.jpg",
                "cdn_url": True,
            }
        },
    ),
    (
        "image set to s3",
        {
            "resize": [
                {"id": "small", "strategy": "landscape", "width": 320, "storage_path": "images/small.jpg"},
                {"id": "large", "strategy": "landscape", "width": 1280, "storage_path": "images/large.jpg"},
            ],
            "s3_store": {"key": "AKIAEXAMPLE", "secret": "s3-secret", "bucket": "assets", "region": "us-east-1"},
        },
    ),
    ("sandbox", {"dev": True}),
]

AUTH = {"auth": {"api_key": "key", "api_secret": "secret"}}


def expected_body(options, **extra):
    body = copy.deepcopy(options)
    if "wait" not in body and "callback_url" not in body:
        body["wait"] = True
    body.update(extra)
    return body


class OptionsUnitTest(TestCase):
    def test_options_are_sent_unchanged_for_urls(self):
        for name, options in OPTION_CASES:
            client, session = self.make_client(make_response(200, {"success": True}))
            original = copy.deepcopy(options)

            client.url("https://example.com/header.jpg", **options)

            expected = expected_body(options, url="https://example.com/header.jpg", **AUTH)
            self.assertEqual(session.last.json, expected, name)
            self.assertEqual(options, original, name + ": options were modified")

    def test_options_are_sent_unchanged_for_uploads(self):
        for name, options in OPTION_CASES:
            client, session = self.make_client(make_response(200, {"success": True}))
            original = copy.deepcopy(options)

            client.upload(io.BytesIO(b"image"), options, filename="header.jpg")

            self.assertEqual(session.last.json, expected_body(options, **AUTH), name)
            self.assertEqual(options, original, name + ": options were modified")

    def test_storage_credentials_are_not_logged(self):
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        logger = logging.getLogger("krakenio")
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        self.addCleanup(logger.removeHandler, handler)
        self.addCleanup(logger.setLevel, logging.NOTSET)

        client, _ = self.make_client(
            make_response(503), make_response(422, {"success": False, "message": "Invalid bucket"}), max_retries=1
        )
        with self.assertRaises(ValidationError):
            client.url("https://example.com/a.jpg", s3_store={"key": "AKIAEXAMPLE", "secret": "s3-secret"})
        logged = " ".join(record.getMessage() for record in records)
        self.assertIn("Invalid bucket", logged)
        for secret in ("AKIAEXAMPLE", "s3-secret", "secret"):
            self.assertNotIn(secret, logged)


class OptionsIntegrationTest(StubServerTestCase):
    """The same options over real HTTP: what the server decodes must match."""

    def test_url_requests(self):
        client = self.client()
        for name, options in OPTION_CASES:
            client.url("https://example.com/header.jpg", options)
            received = self.server.last.json
            expected = expected_body(
                options, url="https://example.com/header.jpg", auth={"api_key": API_KEY, "api_secret": API_SECRET}
            )
            self.assertEqual(received, expected, name)

    def test_uploads(self):
        client = self.client()
        for name, options in OPTION_CASES:
            client.upload(bytearray(b"\x89PNG image"), options, filename="header.png")
            request = self.server.last
            expected = expected_body(options, auth={"api_key": API_KEY, "api_secret": API_SECRET})
            self.assertEqual(json.loads(request.fields["data"]), expected, name)
            self.assertEqual(request.files["file"], ("header.png", "image/png", b"\x89PNG image"), name)

    def test_storage_result_can_be_downloaded(self):
        # With external storage kraked_url points at the bucket; download()
        # fetches it like any other URL.
        client = self.client()
        result = client.url("https://example.com/header.jpg", s3_store={"key": "k", "secret": "s", "bucket": "b"})
        self.assertGreater(len(client.download(result["kraked_url"])), 0)


if __name__ == "__main__":
    unittest.main()
