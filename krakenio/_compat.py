# coding=utf-8
"""Small helpers that hide the differences between Python 2.7 and 3.x."""

import os
import sys

PY2 = sys.version_info[0] == 2

if PY2:  # pragma: no cover (covered on Python 2 only)
    string_types = (str, unicode)  # noqa: F821
    text_type = unicode  # noqa: F821
    binary_types = (bytearray,)
else:  # pragma: no cover (covered on Python 3 only)
    string_types = (str,)
    text_type = str
    binary_types = (bytes, bytearray)


def fspath(value):
    """Return ``value`` as a filesystem path string, or ``None``.

    Accepts strings and path objects (``pathlib.Path`` and anything that
    implements ``__fspath__``). Everything else returns ``None``.
    """
    if isinstance(value, string_types):
        return value
    if hasattr(value, "__fspath__"):
        return value.__fspath__()
    # pathlib on Python 3.5 has no __fspath__ yet
    if type(value).__module__ == "pathlib":
        return str(value)
    return None


def replace_file(src, dst):
    """Move ``src`` over ``dst``, replacing ``dst`` if it exists."""
    try:
        os.replace(src, dst)
    except AttributeError:  # pragma: no cover (Python 2 has no os.replace)
        if os.name == "nt" and os.path.exists(dst):
            os.remove(dst)
        os.rename(src, dst)
