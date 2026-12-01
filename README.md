Official Kraken.io library for Python
=====================================

[![CI](https://github.com/kraken-io/kraken-python/actions/workflows/ci.yml/badge.svg)](https://github.com/kraken-io/kraken-python/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/krakenio.svg)](https://pypi.org/project/krakenio/)

Plug into the power and speed of the [Kraken.io](https://kraken.io/) Image Optimizer from Python: optimize, resize and convert JPEG, PNG, GIF, SVG, WebP, AVIF, HEIC and PDF files, generate image sets, and push the results straight to S3, Google Cloud Storage, Azure, Rackspace or SoftLayer.

* [Installation](#installation)
* [Quick start](#quick-start)
* [Authentication](#authentication)
* [Optimizing images](#optimizing-images)
  * [From a URL](#from-a-url)
  * [By uploading](#by-uploading)
  * [Downloading the result](#downloading-the-result)
* [Wait or callback](#wait-or-callback)
* [Optimization options](#optimization-options)
  * [Lossy optimization and quality](#lossy-optimization-and-quality)
  * [Resizing](#resizing)
  * [Image sets (multiple sizes in one request)](#image-sets-multiple-sizes-in-one-request)
  * [Converting to WebP, AVIF and other formats](#converting-to-webp-avif-and-other-formats)
  * [Metadata, orientation and chroma subsampling](#metadata-orientation-and-chroma-subsampling)
  * [PDF compression](#pdf-compression)
* [External storage](#external-storage)
* [Account status](#account-status)
* [Sandbox mode](#sandbox-mode)
* [Error handling](#error-handling)
* [Timeouts, retries, proxies and logging](#timeouts-retries-proxies-and-logging)
* [Upgrading from 0.2.x](#upgrading-from-02x)
* [Development](#development)
* [License](#license---mit)

## Installation

    pip install krakenio

Supported Python versions: **2.7 and 3.5 to 3.15**. The only dependency is
[requests](https://requests.readthedocs.io/); pip installs the newest version
that supports your Python.

## Quick start

```python
from krakenio import Client

client = Client("your-api-key", "your-api-secret")

result = client.upload("photo.jpg", lossy=True)
print("Saved", result["saved_bytes"], "bytes")

client.download(result, "photo.min.jpg")
```

## Authentication

Sign up for the [Kraken API](https://kraken.io/plans/) and find your **API Key** and **API Secret** under [API Credentials](https://kraken.io/account/api-credentials).

Pass them to the client, or set the `KRAKEN_API_KEY` and `KRAKEN_API_SECRET` environment variables and create the client without arguments:

```python
client = Client("your-api-key", "your-api-secret")
client = Client()  # reads KRAKEN_API_KEY and KRAKEN_API_SECRET
```

The client can be used as a context manager to close its HTTP connections when you are done:

```python
with Client() as client:
    client.url("https://example.com/image.jpg")
```

## Optimizing images

Every method returns the decoded API response as a `dict`. Options can be passed as a dict, as keyword arguments, or both (keyword arguments win):

```python
client.url(image_url, {"lossy": True})
client.url(image_url, lossy=True)
```

If you give neither `wait` nor `callback_url`, the client sends `wait=True`, so the result comes back right away. See [Wait or callback](#wait-or-callback).

### From a URL

The image must be reachable from the internet. HTTP Basic Auth credentials can be part of the URL (`https://user:pass@example.com/image.jpg`).

```python
result = client.url("https://example.com/images/header.jpg", lossy=True)
```

```python
{
    "success": True,
    "file_name": "header.jpg",
    "original_size": 324520,
    "kraked_size": 165358,
    "saved_bytes": 159162,
    "kraked_url": "https://dl.kraken.io/d1aacd2a2280c2ffc7b4906a09f78f46/header.jpg",
}
```

### By uploading

`upload()` accepts a path, the image content as bytes, or any binary file-like object:

```python
from io import BytesIO
from pathlib import Path

client.upload("/path/to/file.jpg", lossy=True)
client.upload(Path("file.jpg"), lossy=True)
client.upload(image_bytes, filename="logo.png")  # bytes or bytearray
client.upload(BytesIO(image_bytes), filename="logo.png")

with open("file.jpg", "rb") as image:  # any open binary file
    client.upload(image)
```

The file name sent to Kraken.io is taken from the path or the file object, or set with `filename=`. Files you pass in are not closed by the client.

> On Python 2, a `str` is a path. Pass image content as a `bytearray` or a `BytesIO`.

### Downloading the result

Optimized images stay on Kraken.io servers **for one hour only**. Download them instead of linking to them:

```python
result = client.url("https://example.com/image.jpg", lossy=True)

client.download(result, "image.min.jpg")  # save to a file (written atomically)
content = client.download(result)  # or get the bytes
client.download(result["kraked_url"], open("out.jpg", "wb"))  # or write to a file object
```

## Wait or callback

* **`wait=True`** keeps the connection open until the image is optimized and returns the result.
* **`callback_url`** returns immediately with an `id`. When the optimization is done, Kraken.io POSTs the result to your URL. Kraken.io recommends this for large files and image sets.

```python
client.url("https://example.com/image.jpg", callback_url="https://your.site/kraken", json=True)
# {"id": "18fede37617a787649c3f60b9f1f280d"}
```

With `json=True` the result is POSTed as JSON (recommended). Otherwise it is form-encoded. `parse_callback()` reads both:

```python
from krakenio import parse_callback


# Flask
@app.route("/kraken", methods=["POST"])
def kraken_callback():
    result = parse_callback(request.get_data(), request.content_type)
    if result["success"]:
        save(result["id"], result["kraked_url"])
    return ""


# Django
def kraken_callback(request):
    result = parse_callback(request.body, request.content_type)
```

## Optimization options

All options of the [Kraken.io API](https://kraken.io/docs/getting-started) can be passed as they are. The most useful ones are below.

### Lossy optimization and quality

By default Kraken.io optimizes losslessly. Lossy optimization saves up to 90% of the file size with hardly any visible difference. `quality` (1-100) is used only together with `lossy`:

```python
client.upload("photo.jpg", lossy=True)
client.upload("photo.jpg", lossy=True, quality=75)
```

### Resizing

```python
client.upload("photo.jpg", resize={"width": 800, "height": 600, "strategy": "auto"})
```

| Strategy | Parameters | Result |
|---|---|---|
| `exact` | `width`, `height` | Exact size, aspect ratio not kept |
| `portrait` | `height` | Exact height, width follows the aspect ratio |
| `landscape` | `width` | Exact width, height follows the aspect ratio |
| `auto` | `width`, `height` | `portrait` or `landscape`, whichever fits |
| `fit` | `width`, `height`, `crop_mode` | Crops and resizes to fill the box |
| `crop` | `width`, `height`, `crop_mode`, `x`, `y`, `scale` | Crops to the exact size |
| `square` | `size` | A square of `size` pixels |
| `fill` | `width`, `height`, `background` | Fits the image and fills the rest with `background` |

`crop_mode` is one of `c` (default), `n`, `ne`, `e`, `se`, `s`, `sw`, `w`, `nw` (or `t`, `tr`, `r`, `br`, `b`, `bl`, `l`, `tl`). Add `"enhance": True` to sharpen heavily downsized images. `portrait`, `landscape` and `auto` never enlarge an image.

### Image sets (multiple sizes in one request)

Pass a list of up to 10 resize objects, each with a unique `id`. Each object can override `lossy`, `quality` and `sampling_scheme`:

```python
result = client.upload(
    "photo.jpg",
    lossy=True,
    resize=[
        {"id": "small", "strategy": "landscape", "width": 320},
        {"id": "medium", "strategy": "landscape", "width": 800},
        {"id": "thumb", "strategy": "square", "size": 100, "quality": 60},
        {"id": "original", "strategy": "none"},
    ],
)

for size_id, image in result["results"].items():
    client.download(image, "photo-{0}.jpg".format(size_id))
```

Every size counts against your quota.

### Converting to WebP, AVIF and other formats

```python
client.upload("photo.jpg", lossy=True, convert={"format": "webp"})
client.upload("logo.png", convert={"format": "jpeg", "background": "#ffffff"})
```

`format` is one of `jpeg`, `png`, `gif`, `webp` or `avif`. `background` (HEX, `rgb()` or `rgba()`, white by default) fills transparent areas when converting to a format without transparency. `keep_extension=True` keeps the original file extension.

The older `webp=True` option still works but is deprecated. Use `convert` instead.

### Metadata, orientation and chroma subsampling

```python
client.upload(
    "photo.jpg",
    preserve_meta=["profile", "date", "copyright", "geotag", "orientation"],
    auto_orient=True,  # rotate according to EXIF, then strip the tag
    sampling_scheme="4:4:4",  # JPEG chroma subsampling: 4:2:0 (default), 4:2:2, 4:4:4
)
```

All metadata is stripped by default. `preserve_meta` lists what to keep.

### PDF compression

PDFs are always compressed lossily. Kraken.io picks the settings from the content, or you can set them:

```python
client.upload("report.pdf", level="ebook", quality=60, dpi=150, downsampleType="bicubic")
```

* `level`: `screen`, `ebook`, `printer` or `prepress` (overrides `dpi`)
* `quality`: JPEG quality of embedded images, 1-100 (default 65)
* `dpi`: image resolution
* `downsampleType`: `bicubic`, `average` (default) or `subsample`

See the [PDF compression docs](https://kraken.io/docs/pdf-compression).

## External storage

Kraken.io can store the optimized image directly in your storage. `kraked_url` then points to the stored file. For image sets, give every resize object a `storage_path`.

**Amazon S3**: `key`, `secret` and `bucket` are required. `region` is required unless the bucket is in `us-east-1`. Optional: `path`, `acl` (`public_read` or `private`), `metadata`, `headers`, `tags`.

```python
client.upload(
    "photo.jpg",
    lossy=True,
    s3_store={
        "key": "your-amazon-access-key",
        "secret": "your-amazon-secret-key",
        "bucket": "destination-bucket",
        "region": "us-east-1",
        "path": "images/photo.jpg",
    },
)
```

**Google Cloud Storage**: `bucket` and `credentials` (the service account JSON as a dict). Optional: `path`, `acl` (`private` or `publicRead`), `metadata`.

```python
import json

with open("service-account.json") as f:
    credentials = json.load(f)

client.url(
    "https://example.com/image.png",
    gcs_store={
        "bucket": "your-bucket",
        "path": "images/image.png",
        "credentials": credentials,
    },
)
```

**Microsoft Azure**: `account`, `key`, `container`. Optional: `path`, `metadata`, `headers`.

```python
client.upload(
    "photo.jpg",
    azure_store={
        "account": "your-account",
        "key": "your-key",
        "container": "images",
        "path": "photo.jpg",
    },
)
```

**Rackspace Cloud Files**: `user`, `key`, `container`. Optional: `region` (default `iad`), `path`, `ssl`.

```python
client.upload("photo.jpg", cf_store={"user": "your-user", "key": "your-key", "container": "images"})
```

**SoftLayer Object Storage**: `user`, `key`, `container`, `region`. Optional: `path`, `cdn_url`.

```python
client.upload(
    "photo.jpg",
    sl_store={
        "user": "your-user",
        "key": "your-key",
        "container": "images",
        "region": "ams01",
    },
)
```

## Account status

```python
status = client.user_status()
```

```python
{
    "success": True,
    "active": True,
    "plan_name": "Enterprise",
    "quota_total": 64424509440,
    "quota_used": 313271610,
    "quota_remaining": 64111237830,
}
```

Quota values are in bytes.

## Sandbox mode

In sandbox mode Kraken.io validates your request but does not optimize the image and **does not charge your quota**. The numbers in the response are made up. Use it to test your integration:

```python
client = Client("your-api-key", "your-api-secret", sandbox=True)  # every request
client.url("https://example.com/image.jpg", dev=True)  # one request
```

Differences from real requests:

* The image URL is not fetched, so a broken URL still succeeds.
* `callback_url` is ignored and the result comes back right away.
* Image set results come back as a list instead of a dict keyed by `id`.

## Error handling

Errors raise exceptions. All of them derive from `krakenio.KrakenError`:

| Exception | When |
|---|---|
| `BadRequestError` | HTTP 400: the request is not valid JSON |
| `AuthenticationError` | HTTP 401: wrong API key or secret |
| `PaymentRequiredError` | HTTP 402: the account is overdue |
| `AccountSuspendedError` | HTTP 403: the account is suspended |
| `FileTooLargeError` | HTTP 413: the file is too large for your plan |
| `UnsupportedMediaTypeError` | HTTP 415: unsupported file type |
| `ValidationError` | HTTP 422: wrong or missing option, or the image URL could not be fetched |
| `RateLimitError` | HTTP 429: too many requests |
| `ServerError` | HTTP 5xx: a problem on the Kraken.io side, safe to retry |
| `KrakenAPIError` | Base class of all of the above, and any other API error |
| `KrakenConnectionError` | The API could not be reached |
| `KrakenTimeoutError` | The API did not answer in time |
| `KrakenResponseError` | The API answered with something that is not JSON |

```python
from krakenio import Client, KrakenAPIError, KrakenError, ValidationError

try:
    result = client.url("https://example.com/missing.jpg")
except ValidationError as error:
    print("Check the request:", error.message)
except KrakenAPIError as error:
    print("API error", error.status_code, error.message, error.data)
except KrakenError as error:
    print("Could not talk to Kraken.io:", error)
```

`user_status()` with unknown credentials raises a `KrakenAPIError` with status 404 (`"User not found"`) rather than 401.

To check a `success` flag instead of catching exceptions, create the client with `raise_errors=False`:

```python
client = Client("your-api-key", "your-api-secret", raise_errors=False)
result = client.url("https://example.com/image.jpg")
if result["success"]:
    print(result["kraked_url"])
else:
    print(result["message"], result.get("status_code"))
```

Mistakes in your own code (a missing file, an empty URL, options that are not a dict) always raise `ValueError`, `TypeError` or `IOError`.

## Timeouts, retries, proxies and logging

```python
import requests

session = requests.Session()
session.proxies = {"https": "http://proxy.local:3128"}

client = Client(
    "your-api-key",
    "your-api-secret",
    timeout=(10, 300),  # seconds to connect, seconds to wait for the result (default (10, 120))
    max_retries=3,  # retry HTTP 429/5xx and failed connections (default 0)
    retry_backoff=1.0,  # 1s, 2s, 4s, ... or what the Retry-After header says
    session=session,  # proxies, custom adapters, ... (not closed by the client)
)
```

Retries are off by default because a request that reached the API may be optimized and charged twice. Read timeouts are never retried, since the API may still be working on the image.

The client logs to the `krakenio` logger (retries as warnings, API errors as debug messages) and never prints.

## Upgrading from 0.2.x

0.3.0 is compatible with code written for 0.2.x:

* `Client(api_key, api_secret)`, `url(image_url, params)`, `upload(file_path, params)`, `upload_bytesio(img, params)` and `user_status()` still work.
* API errors still raise an exception that is a `requests.HTTPError`, now with `status_code`, `message` and `data`. Errors are no longer printed to stderr.

What is new:

* Python 2.7 and 3.5 to 3.15 are supported. The `urllib3<2.0` pin is gone.
* Every request has a timeout. Before, only `upload_bytesio` had one, and the other calls could hang forever.
* Options can be keyword arguments, `params` is optional, and `wait=True` is the default.
* `upload()` takes paths, `pathlib.Path`, bytes and any file-like object.
* New: `download()`, `parse_callback()`, `sandbox`, `max_retries`, `raise_errors`, `session`, credentials from environment variables, and typed exceptions.
* `__version__` is now correct (0.2.0 reported "2.0.0").

## Development

The tests use only the standard library and need no API keys.

```bash
make test       # newest Python, with 100% coverage required
make test-all   # every supported Python installed on this machine (2.7, 3.5 - 3.15)
```

`scripts/test-matrix.sh` finds `pythonX.Y` on your `PATH` and in `~/.pyenv/versions`, and installs the dependencies into `.matrix/` (no virtualenv needed). CI runs the same suite on all versions in the official `python` Docker images.

The suite has three layers:

* `tests/test_client.py` and `tests/test_errors_and_helpers.py`: unit tests against an in-memory fake session.
* `tests/test_integration.py`: real HTTP against a local stub of the Kraken.io API (`tests/support/stub_server.py`) for uploads, downloads, timeouts, retries and error pages.
* `tests/test_live.py`: the real API, skipped unless `KRAKEN_LIVE=1`. Not part of CI; run it locally.

To run the live tests, put your credentials in a `.env` file (it is git-ignored) or export them:

```bash
cat > .env <<'EOF'
KRAKEN_API_KEY=your-api-key
KRAKEN_API_SECRET=your-api-secret
EOF

make live       # sandbox mode: does not charge your quota
make live-full  # also one real optimization and download (charged)
```

### Releasing

1. Set the version in `krakenio/version.py` and move the changes in `CHANGELOG.md` under that version.
2. Merge to `master`.
3. Publish a GitHub Release with the tag `vX.Y.Z`. The `Publish to PyPI` workflow runs the tests, builds the package and uploads it with PyPI Trusted Publishing.

## LICENSE - MIT

Copyright (c) 2013-2026 Nekkra UG

Permission is hereby granted, free of charge, to any person
obtaining a copy of this software and associated documentation
files (the "Software"), to deal in the Software without
restriction, including without limitation the rights to use,
copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following
conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
OTHER DEALINGS IN THE SOFTWARE.
