#!/usr/bin/env bash
# Run the test suite on every Python interpreter found on this machine.
#
#   scripts/test-matrix.sh                 # all supported versions that are installed
#   scripts/test-matrix.sh 2.7 3.15        # only these versions
#   KRAKEN_LIVE=1 scripts/test-matrix.sh 3.13   # include the live API tests
#
# Interpreters are looked up as pythonX.Y on PATH and in ~/.pyenv/versions.
# Dependencies are installed with your pip configuration (set
# PIP_MATRIX_INDEX_URL to use another index) into .matrix/<version>
# (pip --target), so no virtualenv is
# needed and the system Python is left alone.
set -u
cd "$(dirname "$0")/.."

SUPPORTED="2.7 3.5 3.6 3.7 3.8 3.9 3.10 3.11 3.12 3.13 3.14 3.15"
VERSIONS="${*:-$SUPPORTED}"
COVERAGE_VERSION="${COVERAGE_VERSION:-}"   # e.g. 3.13: enforce 100% coverage on that version

find_python() {
    local version="$1" candidate
    for candidate in "python$version" ~/.pyenv/versions/"$version"*/bin/python"$version"; do
        if command -v "$candidate" >/dev/null 2>&1 \
            && "$candidate" -c "import sys; sys.exit(0 if '%d.%d' % sys.version_info[:2] == '$version' else 1)" 2>/dev/null; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

passed=() failed=() missing=()
for version in $VERSIONS; do
    python="$(find_python "$version")" || { missing+=("$version"); continue; }
    target=".matrix/$version"
    echo "=== Python $version ($python)"
    if [ ! -f "$target/.installed" ]; then
        mkdir -p "$target"
        "$python" -m pip install --quiet --disable-pip-version-check ${PIP_MATRIX_INDEX_URL:+--index-url "$PIP_MATRIX_INDEX_URL"} --target "$target" requests coverage \
            && touch "$target/.installed" || { failed+=("$version (pip)"); continue; }
    fi
    if PYTHONPATH="$target:." "$python" -m coverage run --rcfile=setup.cfg -m unittest discover -s tests -t . \
        && PYTHONPATH="$target:." "$python" -m coverage report --rcfile=setup.cfg \
            $( [ "$version" = "$COVERAGE_VERSION" ] && echo --fail-under=100 ); then
        passed+=("$version")
    else
        failed+=("$version")
    fi
done

echo
echo "passed:  ${passed[*]:-none}"
echo "failed:  ${failed[*]:-none}"
echo "missing: ${missing[*]:-none}"
[ ${#failed[@]} -eq 0 ]
