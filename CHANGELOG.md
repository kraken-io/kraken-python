# Changelog

## 0.3.0 (2026-12-01)

Compatible with code written for 0.2.x. See "Upgrading from 0.2.x" in the README.

### Added
- Support for Python 2.7 and 3.5 to 3.15, tested on every version.
- `download()`: save an optimized image to a path (atomically), a file object, or get the bytes. Accepts a `kraked_url` or a result dict.
- `parse_callback()`: decode the result POSTed to `callback_url`, both JSON and form-encoded.
- `upload()` takes paths, `pathlib.Path`, `bytes`/`bytearray` and any binary file-like object, with an optional `filename`.
- Options as keyword arguments (`client.url(url, lossy=True)`). `params` is optional.
- `wait=True` is sent when neither `wait` nor `callback_url` is given.
- `Client(sandbox=True)` sends `"dev": true` (validated but not optimized or charged).
- Credentials from the `KRAKEN_API_KEY` and `KRAKEN_API_SECRET` environment variables.
- Typed exceptions per HTTP status (`AuthenticationError`, `ValidationError`, `ServerError`, ...) with `status_code`, `message` and `data`. They still derive from `requests.HTTPError`, `requests.ConnectionError` and `requests.Timeout`.
- `raise_errors=False` to get errors back as `{"success": False, "message": ..., "status_code": ...}`.
- Opt-in retries (`max_retries`, `retry_backoff`, `Retry-After`) for HTTP 429/5xx and failed connections. Uploads are re-sent complete on every attempt.
- `session=` for proxies and custom adapters, `base_url=`, `user_agent=`, and use as a context manager.
- Type information (`py.typed`).
- Test suite: unit tests, integration tests against a local stub API, and opt-in live tests (run locally). 100% line and branch coverage. GitHub Actions CI.

### Fixed
- `__version__` said "2.0.0" while the package was 0.2.0.
- `url()` and `upload()` and `user_status()` had no timeout and could hang forever.
- A non-JSON response with HTTP 200 raised a bare `JSONDecodeError`; an HTML error page is now reported with its status and an excerpt.
- Errors were printed to stderr. They now go to the `krakenio` logger.

### Changed
- `requests>=2.20.0` instead of `requests>=2.28.0` plus `urllib3<2.0`.
- Default timeout: 10 seconds to connect, 300 seconds for the response.
- A response with `"success": false` raises `KrakenAPIError` even with HTTP 200. Use `raise_errors=False` to get it back as a dict.
- The User-Agent is now `kraken-python/<version> (Python/<version>; requests/<version>; ...)`.
