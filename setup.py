# coding=utf-8
import io
import os
import re

from setuptools import find_packages, setup

HERE = os.path.abspath(os.path.dirname(__file__))


def read(*parts):
    with io.open(os.path.join(HERE, *parts), encoding="utf-8") as handle:
        return handle.read()


VERSION = re.search(r'^__version__ = "([^"]+)"', read("krakenio", "version.py"), re.M).group(1)

setup(
    name="krakenio",
    version=VERSION,
    description="Official Python client for the Kraken.io image optimization API",
    long_description=read("README.md"),
    long_description_content_type="text/markdown",
    url="https://github.com/kraken-io/kraken-python",
    project_urls={
        "Documentation": "https://kraken.io/docs/getting-started",
        "Changelog": "https://github.com/kraken-io/kraken-python/blob/master/CHANGELOG.md",
        "Source": "https://github.com/kraken-io/kraken-python",
    },
    author="Nekkra UG",
    author_email="support@kraken.io",
    license="MIT",
    keywords=["kraken", "kraken.io", "image", "optimizer", "compression", "resize", "webp", "avif"],
    packages=find_packages(exclude=["tests", "tests.*"]),
    package_data={"krakenio": ["py.typed"]},
    zip_safe=False,
    python_requires=">=2.7, !=3.0.*, !=3.1.*, !=3.2.*, !=3.3.*, !=3.4.*",
    # pip picks the newest requests that still supports the running Python
    install_requires=["requests>=2.20.0"],
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Natural Language :: English",
        "Operating System :: OS Independent",
        "Programming Language :: Python",
        "Programming Language :: Python :: 2",
        "Programming Language :: Python :: 2.7",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.5",
        "Programming Language :: Python :: 3.6",
        "Programming Language :: Python :: 3.7",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Programming Language :: Python :: 3.15",
        "Topic :: Multimedia :: Graphics",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Typing :: Typed",
    ],
)
