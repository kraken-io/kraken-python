# Development tasks. Tests need no virtualenv; lint and build need the tools in requirements-dev.txt.
#   make test           # newest installed Python, with coverage
#   make test-all       # every supported Python found on this machine (2.7, 3.5 - 3.15)
#   make live           # tests against the real API in sandbox mode (needs .env or KRAKEN_API_KEY/SECRET)
#   make live-full      # also one real, charged optimization + download
#   make lint           # ruff + mypy (needs: pip install ruff mypy types-requests)
#   make build          # sdist + universal wheel into dist/

PYTHON ?= 3.15

.PHONY: test test-all live live-full lint build clean

test:
	COVERAGE_VERSION=$(PYTHON) scripts/test-matrix.sh $(PYTHON)

test-all:
	COVERAGE_VERSION=$(PYTHON) scripts/test-matrix.sh

live:
	KRAKEN_LIVE=1 scripts/test-matrix.sh $(PYTHON)

live-full:
	KRAKEN_LIVE=1 KRAKEN_LIVE_FULL=1 scripts/test-matrix.sh $(PYTHON)

lint:
	ruff check .
	ruff format --check .
	mypy

build:  # needs: pip install build twine
	rm -rf build dist *.egg-info
	python$(PYTHON) -m build
	python$(PYTHON) -m twine check --strict dist/*

clean:
	rm -rf .matrix build dist *.egg-info .coverage htmlcov .mypy_cache .ruff_cache
	find krakenio tests \( -name __pycache__ -o -name '*.pyc' \) -prune -exec rm -rf {} +
