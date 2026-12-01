# coding=utf-8
"""Helpers for the results Kraken.io POSTs to your ``callback_url``."""

import json

try:  # pragma: no cover
    from urllib.parse import parse_qsl
except ImportError:  # pragma: no cover (Python 2)
    from urlparse import parse_qsl  # type: ignore

from krakenio._compat import text_type

try:  # pragma: no cover
    from typing import Any, Dict, Optional  # noqa: F401
except ImportError:  # pragma: no cover (Python 2 without the typing backport)
    pass


def parse_callback(body, content_type=None):
    # type: (Any, Optional[str]) -> Dict[str, Any]
    """Decode the optimization result that Kraken.io POSTs to ``callback_url``.

    Kraken.io sends JSON when the request had ``"json": True`` (recommended)
    and ``application/x-www-form-urlencoded`` otherwise. Both are handled.
    In form-encoded results, ``"true"``/``"false"`` become booleans and
    whole numbers become ``int``.

    Example with Flask::

        @app.route("/kraken", methods=["POST"])
        def kraken_callback():
            result = parse_callback(request.get_data(), request.content_type)

    :param body: The raw request body (``bytes`` or ``str``).
    :param content_type: The ``Content-Type`` header, if known.
    :raises ValueError: If the body cannot be decoded.
    """
    if not isinstance(body, text_type):
        body = bytes(body).decode("utf-8")
    text = body.strip()
    if not text:
        raise ValueError("Callback body is empty")
    is_json = "json" in (content_type or "").lower() or text.startswith("{")
    if is_json:
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError("Callback body is not a JSON object")
        return result
    pairs = parse_qsl(text, keep_blank_values=True, strict_parsing=True)
    return dict((key, _convert(value)) for key, value in pairs)


def _convert(value):
    if value == "true":
        return True
    if value == "false":
        return False
    if value.isdigit() or (value.startswith("-") and value[1:].isdigit()):
        return int(value)
    return value
