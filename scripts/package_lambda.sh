#!/usr/bin/env bash
# Packages the calc Lambda zip (project + `calc` and `server` extras + the ephemeris
# kernel) into build/lambda.zip. Wheels are fetched for Lambda's platform (Linux x86_64,
# Python 3.12) even when run on a Mac.
#
# Usage: ./scripts/package_lambda.sh
#
# CI runs this after `terraform apply`, then pushes the result with
# `aws lambda update-function-code --zip-file fileb://build/lambda.zip`.
set -euo pipefail
cd "$(dirname "$0")/.."

KERNEL="src/astrolocator/data/ephemeris/de440s.bsp"
[[ -f $KERNEL ]] || { echo "missing $KERNEL: run scripts/fetch_ephemeris.py first" >&2; exit 1; }

rm -rf build/package build/lambda.zip
mkdir -p build/package

# Dependencies pinned by uv.lock, as platform wheels only. geoip2fast is the exception: it
# publishes no wheel, and building it is safe on any machine because it is pure Python.
uv export --frozen --no-dev --no-emit-project --extra calc --extra server \
  --no-hashes -o build/requirements.txt >/dev/null
uv pip install --target build/package \
  --python-version 3.12 --python-platform x86_64-manylinux_2_28 --only-binary :all: --no-binary geoip2fast \
  -r build/requirements.txt

# The project itself, copied as-is (this includes the git-ignored ephemeris kernel).
cp -R src/astrolocator build/package/astrolocator
find build/package/astrolocator -name __pycache__ -type d -prune -exec rm -rf {} +

cd build/package
# Keep *.dist-info: importlib.metadata reads it at import time (timezonefinder, skyfield).
zip -r -q ../lambda.zip . -x '*.pyc' -x '*/__pycache__/*'
cd ../..

echo "wrote build/lambda.zip ($(du -h build/lambda.zip | cut -f1) zipped, $(du -sh build/package | cut -f1) unzipped)"
