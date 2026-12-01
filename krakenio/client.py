# coding=utf-8
"""Kraken.io API client."""

import errno
import json
import logging
import mimetypes
import os
import platform
import time
import uuid

import requests

from krakenio._compat import binary_types, fspath, replace_file, string_types
from krakenio.errors import (
    KrakenConnectionError,
    KrakenError,
    KrakenResponseError,
    KrakenTimeoutError,
    error_class_for_status,
)
from krakenio.version import __version__

try:  # pragma: no cover
    from typing import IO, Any, Dict, Optional, Tuple  # noqa: F401 (used in type comments)
except ImportError:  # pragma: no cover (Python 2 without the typing backport)
    pass

logger = logging.getLogger("krakenio")
logger.addHandler(logging.NullHandler())

DEFAULT_BASE_URL = "https://api.kraken.io"
#: Seconds to wait for the connection and then for the response. With
#: ``wait`` the API keeps the connection open until the image is fetched and
#: optimized, which can take minutes for large files, PDFs and image sets.
DEFAULT_TIMEOUT = (10, 300)
#: Status codes that are retried when ``max_retries`` is set.
RETRY_STATUS_CODES = frozenset([429, 500, 502, 503, 504])
DEFAULT_FILENAME = "image"
_CHUNK_SIZE = 64 * 1024


def _default_user_agent():
    return "kraken-python/{0} (Python/{1}; requests/{2}; +https://github.com/kraken-io/kraken-python)".format(
        __version__, platform.python_version(), requests.__version__
    )


class Client(object):
    """Client for the Kraken.io image optimization API.

    :param api_key: Your API key. Defaults to the ``KRAKEN_API_KEY``
        environment variable.
    :param api_secret: Your API secret. Defaults to the ``KRAKEN_API_SECRET``
        environment variable.
    :param timeout: Seconds to wait for the API, as a number or a
        ``(connect, read)`` tuple. ``None`` waits forever.
    :param sandbox: Send ``"dev": true`` with every optimization request. The
        API validates the request but does not optimize the image or charge
        your quota, and returns made-up numbers. Use it in your own tests.
    :param max_retries: How many times to retry a request that failed with
        HTTP 429 or 5xx, or because the connection could not be made.
        Defaults to 0: a retried request may be optimized (and charged)
        twice if the first attempt reached the API.
    :param retry_backoff: Seconds to wait before the first retry. Doubles on
        every retry. A ``Retry-After`` header from the API wins.
    :param raise_errors: Raise :class:`~krakenio.errors.KrakenError` on
        errors (default). With ``False``, methods return the error as a dict
        instead: ``{"success": False, "message": "...", "status_code": 401}``.
    :param session: A ``requests.Session`` to send requests with, e.g. to set
        proxies or mount adapters. The client does not close it.
    :param base_url: API base URL. Change it to point at a test server.
    :param user_agent: Override the ``User-Agent`` header.
    """

    def __init__(
        self,
        api_key=None,
        api_secret=None,
        timeout=DEFAULT_TIMEOUT,
        sandbox=False,
        max_retries=0,
        retry_backoff=1.0,
        raise_errors=True,
        session=None,
        base_url=DEFAULT_BASE_URL,
        user_agent=None,
    ):
        # type: (Optional[str], Optional[str], Any, bool, int, float, bool, Optional[requests.Session], str, Optional[str]) -> None
        if api_key is None:
            api_key = os.environ.get("KRAKEN_API_KEY")
        if api_secret is None:
            api_secret = os.environ.get("KRAKEN_API_SECRET")
        if not api_key:
            raise ValueError("Please provide a Kraken.io API Key (or set KRAKEN_API_KEY)")
        if not api_secret:
            raise ValueError("Please provide a Kraken.io API Secret (or set KRAKEN_API_SECRET)")
        if max_retries < 0:
            raise ValueError("max_retries must be 0 or more")

        self.api_key = api_key
        self.api_secret = api_secret
        self.timeout = timeout
        self.sandbox = sandbox
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self.raise_errors = raise_errors

        base_url = base_url.rstrip("/")
        self.api_base_url = base_url + "/"
        self.api_v1_url = self.api_base_url + "v1/"
        self.auth = {"auth": {"api_key": api_key, "api_secret": api_secret}}
        self.headers = {
            "User-Agent": user_agent or _default_user_agent(),
            "Content-Type": "application/json",
        }

        self._session = session
        self._owns_session = session is None
        self._sleep = time.sleep

    def url(self, image_url, params=None, **options):
        # type: (str, Optional[Dict[str, Any]], Any) -> Dict[str, Any]
        """Optimize an image that is reachable by URL.

        Options can be passed as a dict, as keyword arguments, or both
        (keyword arguments win)::

            client.url("https://example.com/a.jpg", lossy=True)
            client.url("https://example.com/a.jpg", {"lossy": True})

        If neither ``wait`` nor ``callback_url`` is given, ``wait=True`` is
        used, so the result comes back in the response.

        :returns: The decoded API response, e.g. ``{"success": True,
            "kraked_url": "...", ...}``.
        """
        if not image_url or not isinstance(image_url, string_types):
            raise ValueError("Please provide a valid image URL for optimization")
        request_data = self._build_options(params, options)
        request_data["url"] = image_url
        return self._call(self._post_json, self.api_v1_url + "url", request_data)

    def upload(self, file=None, params=None, filename=None, **options):
        # type: (Any, Optional[Dict[str, Any]], Optional[str], Any) -> Dict[str, Any]
        """Upload and optimize an image.

        :param file: A path (``str`` or ``pathlib.Path``), the image content
            as ``bytes``, or a binary file-like object (an open file,
            ``io.BytesIO``, ...). File objects are not closed.
        :param params: Optimization options as a dict.
        :param filename: File name sent to the API. Defaults to the name of
            the file, or ``"image"`` for bytes and anonymous streams.
        :param options: Optimization options as keyword arguments.
        """
        if file is None and "file_path" in options:  # 0.2.x keyword name
            file = options.pop("file_path")
        request_data = self._build_options(params, options)
        source = _UploadSource(file, filename)
        return self._call(self._post_upload, source, request_data)

    def upload_bytesio(self, img, params=None, filename=None, **options):
        # type: (Any, Optional[Dict[str, Any]], Optional[str], Any) -> Dict[str, Any]
        """Upload an image from a file-like object. Same as :meth:`upload`,
        kept for compatibility with 0.2.x."""
        if img is None or not hasattr(img, "read"):
            raise ValueError("Please provide a valid file-like object, e.g. io.BytesIO")
        return self.upload(img, params, filename=filename, **options)

    def user_status(self):
        # type: () -> Dict[str, Any]
        """Account status and quota: ``active``, ``plan_name``,
        ``quota_total``, ``quota_used`` and ``quota_remaining`` (bytes)."""
        return self._call(self._post_json, self.api_base_url + "user_status", dict(self.auth))

    def download(self, result, destination=None):
        # type: (Any, Any) -> Any
        """Download an optimized image.

        Optimized images stay on Kraken.io servers for one hour only, so
        download them instead of linking to them.

        :param result: A ``kraked_url``, or a result dict that contains one.
            With ``callback_url`` the first response only has an ``id``;
            download from the result POSTed to your callback instead.
        :param destination: A path to save the file to (written atomically),
            a binary file-like object to write to, or ``None``.
        :returns: The path for a path destination, the file object for a file
            destination, or the image content as ``bytes`` for ``None``.
        """
        if isinstance(result, dict):
            kraked_url = result.get("kraked_url")
            if not kraked_url and "id" in result:
                raise ValueError(
                    "This result has no kraked_url yet. With callback_url the optimized image is sent to your "
                    "callback URL: download it from the result posted there."
                )
        else:
            kraked_url = result
        if not kraked_url or not isinstance(kraked_url, string_types):
            raise ValueError("Please provide a kraked_url or a result that contains one")
        return self._call(self._download, kraked_url, destination)

    def close(self):
        # type: () -> None
        """Close the HTTP session if the client created it."""
        if self._session is not None and self._owns_session:
            self._session.close()
            self._session = None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    @property
    def session(self):
        # type: () -> requests.Session
        if self._session is None:
            self._session = requests.Session()
        return self._session

    def _build_options(self, params, options):
        if params is not None and not isinstance(params, dict):
            raise TypeError("params must be a dict, got {0}".format(type(params).__name__))
        request_data = {}
        request_data.update(params or {})
        request_data.update(options)
        if "wait" not in request_data and "callback_url" not in request_data:
            request_data["wait"] = True
        if self.sandbox and "dev" not in request_data:
            request_data["dev"] = True
        request_data.update(self.auth)
        return request_data

    def _call(self, method, *args):
        try:
            return method(*args)
        except KrakenError as error:
            if self.raise_errors:
                raise
            return error.to_dict()

    def _post_json(self, endpoint, request_data):
        body = json.dumps(request_data)

        def send():
            return self.session.post(endpoint, headers=self.headers, data=body, timeout=self.timeout)

        return self._handle_response(self._send(send, endpoint))

    def _post_upload(self, source, request_data):
        endpoint = self.api_v1_url + "upload"
        data = {"data": json.dumps(request_data)}
        headers = {"User-Agent": self.headers["User-Agent"]}
        with source:

            def send():
                files = {"file": source.open_for_attempt()}
                return self.session.post(endpoint, headers=headers, files=files, data=data, timeout=self.timeout)

            return self._handle_response(self._send(send, endpoint, can_retry=source.can_retry))

    def _download(self, kraked_url, destination):
        headers = {"User-Agent": self.headers["User-Agent"]}

        def send():
            return self.session.get(kraked_url, headers=headers, timeout=self.timeout, stream=True)

        response = self._send(send, kraked_url)
        try:
            if not response.ok:
                message = "Could not download {0} (HTTP {1}). Optimized images are kept for one hour only.".format(
                    kraked_url, response.status_code
                )
                raise error_class_for_status(response.status_code)(
                    message, status_code=response.status_code, response=response
                )
            path = fspath(destination)
            if destination is None:
                return response.content
            if path is not None:
                _write_atomically(response, path)
                return path
            _copy_to(response, destination)
            return destination
        finally:
            response.close()

    def _send(self, send, url, can_retry=True):
        """Call ``send`` and retry it as configured. Network errors become
        :class:`KrakenConnectionError` or :class:`KrakenTimeoutError`."""
        attempt = 0
        while True:
            retry_after = None
            try:
                response = send()
            except requests.ConnectTimeout as error:
                # Nothing reached the API yet, so this is safe to retry.
                if not (can_retry and attempt < self.max_retries):
                    raise KrakenTimeoutError("Timed out connecting to {0}: {1}".format(url, error))
            except requests.Timeout as error:
                # The API may still be working on the image: never retried.
                raise KrakenTimeoutError("Timed out waiting for {0}: {1}".format(url, error))
            except requests.ConnectionError as error:
                if not (can_retry and attempt < self.max_retries):
                    raise KrakenConnectionError("Could not connect to {0}: {1}".format(url, error))
            else:
                if not (can_retry and attempt < self.max_retries and response.status_code in RETRY_STATUS_CODES):
                    return response
                retry_after = _retry_after_seconds(response)
                response.close()

            delay = retry_after if retry_after is not None else self.retry_backoff * (2**attempt)
            attempt += 1
            logger.warning(
                "Kraken.io request to %s failed, retry %d of %d in %.1fs", url, attempt, self.max_retries, delay
            )
            self._sleep(delay)

    def _handle_response(self, response):
        """Decode an API response, raising :class:`KrakenError` on errors."""
        status = response.status_code
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            data = None

        if 200 <= status < 300:
            if data is None:
                raise KrakenResponseError(
                    "Unexpected response from Kraken.io API (HTTP {0}): {1}".format(status, _excerpt(response)),
                    status_code=status,
                    response=response,
                )
            if data.get("success") is not False:
                return data

        if data is not None and (data.get("message") or data.get("error")):
            message = data.get("message") or data.get("error")
        elif data is None and response.text.strip():
            message = "Kraken.io API error (HTTP {0}): {1}".format(status, _excerpt(response))
        else:
            message = "Kraken.io API error (HTTP {0})".format("{0} {1}".format(status, response.reason or "").strip())
        logger.debug("Kraken.io API error: HTTP %s: %s", status, message)
        raise error_class_for_status(status)(message, status_code=status, data=data, response=response)


class _UploadSource(object):
    """Normalizes the ``file`` argument of :meth:`Client.upload` and makes it
    readable again for every retry."""

    def __init__(self, file, filename=None):
        # type: (Any, Optional[str]) -> None
        self._handle = None  # type: Optional[IO[bytes]]
        self._start = None  # type: Optional[int]
        self.path = None  # type: Optional[str]
        self.content = None  # type: Optional[bytes]
        self.stream = None  # type: Any
        if file is None:
            raise ValueError("Please provide a valid file path, bytes or file-like object")
        path = fspath(file)
        if path is not None:
            if not path:
                raise ValueError("Please provide a valid file path to the image")
            if not os.path.isfile(path):
                # On Python 3 this raises FileNotFoundError
                raise IOError(errno.ENOENT, "File not found", path)
            self.path = path
            default_name = os.path.basename(path)  # type: Optional[str]
        elif isinstance(file, binary_types):
            self.content = bytes(file)
            default_name = None
        elif hasattr(file, "read"):
            self.stream = file
            name = fspath(getattr(file, "name", None))
            default_name = os.path.basename(name) if name else None
            try:
                self._start = file.tell()
            except (AttributeError, IOError, OSError, ValueError):
                pass  # not seekable: sent once, never retried
        else:
            raise TypeError(
                "file must be a path, bytes or a binary file-like object, got {0}".format(type(file).__name__)
            )
        self.filename = filename or default_name or DEFAULT_FILENAME
        self.content_type = mimetypes.guess_type(self.filename)[0] or "application/octet-stream"

    @property
    def can_retry(self):
        return self.stream is None or self._start is not None

    def open_for_attempt(self):
        # type: () -> Tuple[str, Any, str]
        """The ``files`` tuple for one attempt, read from the start again."""
        if self.path is not None:
            if self._handle is not None:
                self._handle.close()
            self._handle = open(self.path, "rb")
            return (self.filename, self._handle, self.content_type)
        if self.content is not None:
            return (self.filename, self.content, self.content_type)
        if self._start is not None:
            self.stream.seek(self._start)
        return (self.filename, self.stream, self.content_type)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        if self._handle is not None:
            self._handle.close()
            self._handle = None


def _retry_after_seconds(response):
    value = response.headers.get("Retry-After")
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def _excerpt(response, limit=200):
    text = " ".join(response.text.split())
    return text[:limit] if text else "(empty body)"


def _copy_to(response, file_obj):
    for chunk in response.iter_content(_CHUNK_SIZE):
        file_obj.write(chunk)


def _write_atomically(response, path):
    """Write to a temporary file next to ``path``, then move it over ``path``
    so an interrupted download never leaves a half-written image behind."""
    directory = os.path.dirname(os.path.abspath(path))
    tmp_path = os.path.join(directory, ".kraken-{0}.part".format(uuid.uuid4().hex))
    # 0o666 minus the umask, like open(path, "wb") would use
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666)
    try:
        with os.fdopen(fd, "wb") as tmp:
            _copy_to(response, tmp)
        replace_file(tmp_path, path)
    except BaseException:
        os.remove(tmp_path)
        raise
