# coding=utf-8
"""A local HTTP server that behaves like the Kraken.io API.

It speaks real HTTP, so the integration tests exercise ``requests``,
multipart encoding, timeouts and downloads end to end, without API keys or
network access. Runs on Python 2.7 and 3.5+.

Behaviour:

* ``POST /v1/url`` and ``POST /v1/upload`` check the credentials and the
  ``wait``/``callback_url`` rule like the real API and answer with a result
  whose ``kraked_url`` points back at this server.
* ``POST /user_status`` answers with an account status.
* ``GET /dl/<id>/<name>`` serves the "optimized" file (the first half of the
  original) and 404 for anything else.
* ``enqueue()`` makes the next requests answer with a scripted response,
  optionally after a delay.
"""

import json
import re
import threading
import time
import uuid

try:  # pragma: no cover
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from socketserver import ThreadingMixIn
except ImportError:  # pragma: no cover (Python 2)
    from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer
    from SocketServer import ThreadingMixIn

API_KEY = "test-key"
API_SECRET = "test-secret"
ORIGINAL_IMAGE = b"\xff\xd8\xff\xe0" + b"remote image bytes " * 64
INVALID_JSON = {"success": False, "message": "Incoming request body does not contain a valid JSON object"}
TOO_MANY_SIZES = {
    "success": False,
    "message": "You must limit the number of resize objects to a maximum of ten per request",
}


class RecordedRequest(object):
    def __init__(self, method, path, headers, body):
        self.method = method
        self.path = path
        self.headers = headers
        self.body = body
        self.json = None
        self.fields = {}
        self.files = {}


class _ThreadingServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class StubKrakenServer(object):
    def __init__(self):
        self.requests = []
        self._scripted = []
        self._downloads = {}
        self._lock = threading.Lock()
        self._httpd = _ThreadingServer(("127.0.0.1", 0), _make_handler(self))
        self._thread = threading.Thread(target=self._httpd.serve_forever)
        self._thread.daemon = True

    @property
    def base_url(self):
        host, port = self._httpd.server_address[:2]
        return "http://{0}:{1}".format(host, port)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(5)

    def reset(self):
        with self._lock:
            del self.requests[:]
            del self._scripted[:]

    def enqueue(self, status=200, body=None, headers=None, delay=0):
        """Answer the next request with this response instead of the default."""
        with self._lock:
            self._scripted.append((status, body, headers or {}, delay))

    @property
    def last(self):
        return self.requests[-1]

    def handle(self, recorded):
        with self._lock:
            self.requests.append(recorded)
            scripted = self._scripted.pop(0) if self._scripted else None
        if scripted is not None:
            status, body, headers, delay = scripted
            if delay:
                time.sleep(delay)
            return status, body, headers

        if recorded.method == "GET":
            match = re.match(r"^/dl/([0-9a-f]+)/", recorded.path)
            content = self._downloads.get(match.group(1)) if match else None
            if content is None:
                return 404, "<html><body>Not Found</body></html>", {"Content-Type": "text/html"}
            return 200, content, {"Content-Type": "application/octet-stream"}

        if recorded.path == "/v1/upload":
            if not recorded.fields.get("data"):
                return 400, INVALID_JSON, {}
            payload = _loads(recorded.fields["data"])
        else:
            payload = _loads(recorded.body)
        recorded.json = payload
        if not isinstance(payload, dict):
            return 400, INVALID_JSON, {}

        auth = payload.get("auth") or {}
        if recorded.path == "/user_status" and (auth.get("api_key"), auth.get("api_secret")) != (API_KEY, API_SECRET):
            # The real API answers 404 here, not 401
            return 404, {"success": False, "error": "User not found", "message": "User not found"}, {}
        if auth.get("api_key") != API_KEY:
            return 401, {"success": False, "message": "Unknown API Key. Please check your API key and try again."}, {}
        if auth.get("api_secret") != API_SECRET:
            return 401, {"success": False, "message": "API secret does not match the API key"}, {}

        if recorded.path == "/user_status":
            return (
                200,
                {
                    "success": True,
                    "active": True,
                    "plan_name": "Enterprise",
                    "quota_total": 64424509440,
                    "quota_used": 313271610,
                    "quota_remaining": 64111237830,
                },
                {},
            )

        if recorded.path not in ("/v1/url", "/v1/upload"):
            return 404, {"success": False, "message": "Not found"}, {}
        if not payload.get("wait") and not payload.get("callback_url"):
            return 422, {"success": False, "message": "You need to specify one of callback_url or wait flags"}, {}

        if recorded.path == "/v1/url":
            if not payload.get("url"):
                return 422, {"success": False, "message": "Couldn't get this file from provided URL."}, {}
            file_name = payload["url"].rstrip("/").split("/")[-1] or "image"
            original = ORIGINAL_IMAGE
        else:
            upload = recorded.files.get("file")
            if upload is None:
                return 422, {"success": False, "message": "File was not provided"}, {}
            file_name, original = upload[0], upload[2]

        resize = payload.get("resize")
        if isinstance(resize, list) and len(resize) > 10:
            return 422, TOO_MANY_SIZES, {}

        if payload.get("callback_url"):
            return 200, {"id": uuid.uuid4().hex}, {}

        if isinstance(resize, list):
            results = {}
            for item in resize:
                results[str(item["id"])] = self._result(file_name, original)
            return 200, {"success": True, "file_name": file_name, "timestamp": int(time.time()), "results": results}, {}

        result = self._result(file_name, original)
        result["success"] = True
        return 200, result, {}

    def _result(self, file_name, original):
        token = uuid.uuid4().hex
        kraked = original[: max(1, len(original) // 2)]
        self._downloads[token] = kraked
        return {
            "file_name": file_name,
            "original_size": len(original),
            "kraked_size": len(kraked),
            "saved_bytes": len(original) - len(kraked),
            "kraked_url": "{0}/dl/{1}/{2}".format(self.base_url, token, file_name),
        }


def _loads(raw):
    try:
        return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except ValueError:
        return None


def parse_multipart(content_type, body):
    """Return ``(fields, files)``; files map name -> (filename, content_type, bytes)."""
    match = re.search(r'boundary="?([^";]+)"?', content_type or "")
    fields, files = {}, {}
    if not match:
        return fields, files
    boundary = b"--" + match.group(1).encode("ascii")
    for part in body.split(boundary)[1:]:
        if part.startswith(b"--"):
            break
        part = part[2:] if part.startswith(b"\r\n") else part
        head, _, content = part.partition(b"\r\n\r\n")
        if content.endswith(b"\r\n"):
            content = content[:-2]
        headers = {}
        for line in head.decode("utf-8").split("\r\n"):
            key, _, value = line.partition(":")
            headers[key.strip().lower()] = value.strip()
        disposition = headers.get("content-disposition", "")
        name = re.search(r'\bname="([^"]*)"', disposition)
        filename = re.search(r'\bfilename="([^"]*)"', disposition)
        if not name:
            continue
        if filename:
            files[name.group(1)] = (filename.group(1), headers.get("content-type"), content)
        else:
            fields[name.group(1)] = content.decode("utf-8")
    return fields, files


def _make_handler(server):
    class Handler(BaseHTTPRequestHandler):
        def _dispatch(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            headers = dict((k.lower(), v) for k, v in self.headers.items())
            recorded = RecordedRequest(self.command, self.path, headers, body)
            if "multipart/form-data" in headers.get("content-type", ""):
                recorded.fields, recorded.files = parse_multipart(headers["content-type"], body)
            status, payload, extra_headers = server.handle(recorded)
            if isinstance(payload, (dict, list)):
                content = json.dumps(payload).encode("utf-8")
                extra_headers.setdefault("Content-Type", "application/json")
            elif isinstance(payload, bytes):
                content = payload
            else:
                content = (payload or "").encode("utf-8")
            try:
                self.send_response(status)
                for key, value in extra_headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except (IOError, OSError):
                pass  # the client gave up (timeout tests)

        do_GET = _dispatch
        do_POST = _dispatch

        def log_message(self, *args):
            pass

    return Handler
