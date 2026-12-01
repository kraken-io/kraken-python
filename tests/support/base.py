# coding=utf-8
import os
import shutil
import tempfile
import unittest

from krakenio import Client
from krakenio._compat import PY2
from tests.support.fakes import FakeSession
from tests.support.stub_server import API_KEY, API_SECRET, StubKrakenServer

TEST_IMAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "test.jpg")


class TestCase(unittest.TestCase):
    if PY2:  # pragma: no cover
        assertRaisesRegex = unittest.TestCase.assertRaisesRegexp
        assertRegex = unittest.TestCase.assertRegexpMatches

    def make_client(self, *outcomes, **kwargs):
        """A client that talks to a FakeSession replaying ``outcomes``."""
        session = FakeSession(*outcomes)
        kwargs.setdefault("session", session)
        client = Client("key", "secret", **kwargs)
        client._sleep = self.sleeps.append
        return client, session

    def setUp(self):
        super(TestCase, self).setUp()
        self.sleeps = []

    def make_tempdir(self):
        path = tempfile.mkdtemp(prefix="krakenio-test-")
        self.addCleanup(shutil.rmtree, path, True)
        return path


class EnvironGuard(object):
    """Temporarily set or remove environment variables."""

    def __init__(self, **values):
        self.values = values
        self.saved = {}

    def __enter__(self):
        for key, value in self.values.items():
            self.saved[key] = os.environ.get(key)
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        return self

    def __exit__(self, *exc_info):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class StubServerTestCase(TestCase):
    server = None

    @classmethod
    def setUpClass(cls):
        cls.server = StubKrakenServer().start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def setUp(self):
        super(StubServerTestCase, self).setUp()
        self.server.reset()

    def client(self, **kwargs):
        kwargs.setdefault("base_url", self.server.base_url)
        client = Client(kwargs.pop("api_key", API_KEY), kwargs.pop("api_secret", API_SECRET), **kwargs)
        client._sleep = self.sleeps.append
        self.addCleanup(client.close)
        return client
