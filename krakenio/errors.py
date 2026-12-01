# coding=utf-8
"""Exceptions raised by the Kraken.io client.

Every exception derives from :class:`KrakenError`. The classes also derive
from the matching ``requests`` exception, so code written for 0.2.x that
catches ``requests.HTTPError``, ``requests.ConnectionError`` or
``requests.Timeout`` keeps working.
"""

import requests


class KrakenError(Exception):
    """Base class for every error raised by this library.

    :ivar message: Human readable error message.
    :ivar status_code: HTTP status code, if the API answered.
    :ivar data: Decoded JSON body of the API response, if there was one.
    :ivar response: The ``requests.Response``, if there was one.
    """

    def __init__(self, message, status_code=None, data=None, response=None):
        super(KrakenError, self).__init__(message)
        self.message = message
        self.status_code = status_code
        self.data = data
        self.response = response
        self.request = getattr(response, "request", None)

    def __str__(self):
        return self.message

    def to_dict(self):
        """The error in the shape of an API error response.

        Used by ``Client(raise_errors=False)``.
        """
        result = {}
        if isinstance(self.data, dict):
            result.update(self.data)
        result["success"] = False
        result["message"] = self.message
        if self.status_code is not None:
            result["status_code"] = self.status_code
        return result


class KrakenAPIError(KrakenError, requests.HTTPError):
    """The API answered with an error (HTTP 4xx/5xx or ``"success": false``)."""


class BadRequestError(KrakenAPIError):
    """HTTP 400: the request body is not valid JSON."""


class AuthenticationError(KrakenAPIError):
    """HTTP 401: unknown API key or wrong API secret."""


class PaymentRequiredError(KrakenAPIError):
    """HTTP 402: the account is overdue."""


class AccountSuspendedError(KrakenAPIError):
    """HTTP 403: the account has been suspended."""


class FileTooLargeError(KrakenAPIError):
    """HTTP 413: the file is larger than your plan allows."""


class UnsupportedMediaTypeError(KrakenAPIError):
    """HTTP 415: the file type is not supported."""


class ValidationError(KrakenAPIError):
    """HTTP 422: a parameter is missing or wrong, or the image URL could not
    be fetched."""


class RateLimitError(KrakenAPIError):
    """HTTP 429: too many requests."""


class ServerError(KrakenAPIError):
    """HTTP 5xx: Kraken.io could not handle the request. Safe to retry."""


class KrakenResponseError(KrakenError, ValueError):
    """The API answered with a successful status but a body that is not a JSON
    object. Derives from ``ValueError`` like the ``JSONDecodeError`` that 0.2.x
    raised in this case."""


class KrakenConnectionError(KrakenError, requests.ConnectionError):
    """The API could not be reached (DNS, refused connection, TLS, ...)."""


class KrakenTimeoutError(KrakenError, requests.Timeout):
    """The API did not answer within the configured timeout."""


_STATUS_ERRORS = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: AccountSuspendedError,
    413: FileTooLargeError,
    415: UnsupportedMediaTypeError,
    422: ValidationError,
    429: RateLimitError,
}


def error_class_for_status(status_code):
    """Return the exception class for an HTTP status code."""
    if status_code in _STATUS_ERRORS:
        return _STATUS_ERRORS[status_code]
    if status_code is not None and status_code >= 500:
        return ServerError
    return KrakenAPIError
