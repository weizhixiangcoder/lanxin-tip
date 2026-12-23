#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for file in tests/check.py tests/recovery.py tests/install.py; do
    /usr/bin/python3 -I "$file"
done
