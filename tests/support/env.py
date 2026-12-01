# coding=utf-8
"""Minimal ``.env`` loader for the live tests (no python-dotenv needed)."""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_dotenv(path=None):
    """Copy ``KEY=VALUE`` lines into ``os.environ`` without overriding
    variables that are already set. Returns the names that were loaded."""
    path = path or os.path.join(ROOT, ".env")
    loaded = []
    if not os.path.isfile(path):
        return loaded
    with io.open(path, encoding="utf-8") as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export ") :]
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key and key not in os.environ:
                os.environ[key] = str(value)
                loaded.append(key)
    return loaded
