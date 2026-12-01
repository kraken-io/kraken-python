# coding=utf-8
"""Official Python client for the Kraken.io image optimization API.

Example::

    from krakenio import Client

    client = Client("your-api-key", "your-api-secret")
    result = client.url("https://example.com/image.jpg", lossy=True)
    client.download(result, "image.min.jpg")
"""

from krakenio.callbacks import parse_callback
from krakenio.client import DEFAULT_BASE_URL, DEFAULT_TIMEOUT, Client
from krakenio.errors import (
    AccountSuspendedError,
    AuthenticationError,
    BadRequestError,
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
from krakenio.version import __version__

__all__ = [
    "AccountSuspendedError",
    "AuthenticationError",
    "BadRequestError",
    "Client",
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT",
    "FileTooLargeError",
    "KrakenAPIError",
    "KrakenConnectionError",
    "KrakenError",
    "KrakenResponseError",
    "KrakenTimeoutError",
    "PaymentRequiredError",
    "RateLimitError",
    "ServerError",
    "UnsupportedMediaTypeError",
    "ValidationError",
    "__version__",
    "parse_callback",
]
