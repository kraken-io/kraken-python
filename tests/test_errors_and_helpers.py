# coding=utf-8
"""Unit tests for krakenio.errors, krakenio.callbacks and krakenio._compat."""

import json
import os
import unittest

import requests

from krakenio import (
    KrakenAPIError,
    KrakenConnectionError,
    KrakenError,
    KrakenResponseError,
    KrakenTimeoutError,
    ServerError,
    ValidationError,
    parse_callback,
)
from krakenio._compat import fspath, replace_file, text_type
from krakenio.errors import error_class_for_status
from tests.support.base import TestCase
from tests.support.fakes import make_response

try:
    import pathlib
except ImportError:  # pragma: no cover (Python 2)
    pathlib = None


class ErrorsTest(TestCase):
    def test_error_class_for_status(self):
        self.assertIs(error_class_for_status(422), ValidationError)
        self.assertIs(error_class_for_status(500), ServerError)
        self.assertIs(error_class_for_status(599), ServerError)
        self.assertIs(error_class_for_status(418), KrakenAPIError)
        self.assertIs(error_class_for_status(200), KrakenAPIError)
        self.assertIs(error_class_for_status(None), KrakenAPIError)

    def test_exception_hierarchy_is_compatible_with_requests(self):
        self.assertTrue(issubclass(KrakenAPIError, requests.HTTPError))
        self.assertTrue(issubclass(KrakenConnectionError, requests.ConnectionError))
        self.assertTrue(issubclass(KrakenTimeoutError, requests.Timeout))
        self.assertTrue(issubclass(KrakenResponseError, ValueError))
        for error_class in (KrakenAPIError, KrakenConnectionError, KrakenTimeoutError, KrakenResponseError):
            self.assertTrue(issubclass(error_class, KrakenError))
            self.assertTrue(issubclass(error_class, requests.RequestException) or error_class is KrakenResponseError)

    def test_attributes(self):
        response = make_response(422, {"success": False, "message": "nope"})
        response.request = requests.Request("POST", "https://api.kraken.io/v1/url").prepare()
        error = ValidationError("nope", status_code=422, data={"success": False, "message": "nope"}, response=response)
        self.assertEqual(error.message, "nope")
        self.assertEqual(str(error), "nope")
        self.assertEqual(error.args, ("nope",))
        self.assertIs(error.response, response)
        self.assertIs(error.request, response.request)

    def test_to_dict(self):
        error = KrakenAPIError("nope", status_code=401, data={"success": False, "message": "x", "extra": 1})
        self.assertEqual(error.to_dict(), {"success": False, "message": "nope", "status_code": 401, "extra": 1})
        self.assertEqual(KrakenError("down").to_dict(), {"success": False, "message": "down"})

    def test_errors_can_be_raised_and_caught_as_requests_errors(self):
        try:
            raise KrakenAPIError("nope", status_code=500)
        except requests.HTTPError as error:
            self.assertEqual(error.status_code, 500)


class ParseCallbackTest(TestCase):
    RESULT = {
        "id": "18fede37617a787649c3f60b9f1f280d",
        "success": True,
        "file_name": "file.jpg",
        "original_size": 324520,
        "kraked_size": 165358,
        "saved_bytes": 159162,
        "kraked_url": "https://dl.kraken.io/18fede37617a787649c3f60b9f1f280d/file.jpg",
    }

    def test_json_bytes(self):
        body = json.dumps(self.RESULT).encode("utf-8")
        self.assertEqual(parse_callback(body, "application/json"), self.RESULT)

    def test_json_text_without_content_type(self):
        self.assertEqual(parse_callback("  " + json.dumps(self.RESULT) + "\n"), self.RESULT)

    def test_json_bytearray(self):
        self.assertEqual(parse_callback(bytearray(b'{"id": "x"}')), {"id": "x"})

    def test_form_encoded(self):
        body = (
            "id=18fede37617a787649c3f60b9f1f280d&success=true&file_name=file.jpg&original_size=324520"
            "&kraked_size=165358&saved_bytes=159162"
            "&kraked_url=https%3A%2F%2Fdl.kraken.io%2F18fede37617a787649c3f60b9f1f280d%2Ffile.jpg"
        )
        self.assertEqual(parse_callback(body.encode("ascii"), "application/x-www-form-urlencoded"), self.RESULT)

    def test_form_encoded_values(self):
        result = parse_callback(b"success=false&message=File+type+not+supported&n=-12&empty=&dash=-")
        self.assertEqual(
            result, {"success": False, "message": "File type not supported", "n": -12, "empty": "", "dash": "-"}
        )

    def test_invalid_bodies(self):
        for body, content_type in (
            (b"", None),
            (b"   ", None),
            (b"{not json", None),
            (b"[1, 2]", "application/json"),
            (b"no equals sign", "application/x-www-form-urlencoded"),
        ):
            with self.assertRaises(ValueError):
                parse_callback(body, content_type)


class CompatTest(TestCase):
    def test_fspath(self):
        self.assertEqual(fspath("a/b.jpg"), "a/b.jpg")
        self.assertEqual(fspath(text_type("a/b.jpg")), text_type("a/b.jpg"))
        self.assertIsNone(fspath(None))
        self.assertIsNone(fspath(42))
        self.assertIsNone(fspath(object()))

    def test_fspath_protocol(self):
        class PathLike(object):
            def __fspath__(self):
                return "/tmp/x.png"

        self.assertEqual(fspath(PathLike()), "/tmp/x.png")

    def test_fspath_for_old_pathlib(self):
        # pathlib on Python 3.5 has no __fspath__
        OldPath = type("PurePosixPath", (object,), {"__str__": lambda self: "/old/path.jpg"})
        OldPath.__module__ = "pathlib"
        self.assertEqual(fspath(OldPath()), "/old/path.jpg")

    @unittest.skipIf(pathlib is None, "pathlib is not available")
    def test_fspath_pathlib(self):
        self.assertEqual(fspath(pathlib.PurePosixPath("/a/b.jpg")), "/a/b.jpg")

    def test_replace_file(self):
        directory = self.make_tempdir()
        src, dst = os.path.join(directory, "src"), os.path.join(directory, "dst")
        for path, content in ((src, b"new"), (dst, b"old")):
            with open(path, "wb") as handle:
                handle.write(content)
        replace_file(src, dst)
        self.assertEqual(os.listdir(directory), ["dst"])
        with open(dst, "rb") as handle:
            self.assertEqual(handle.read(), b"new")


if __name__ == "__main__":
    unittest.main()
