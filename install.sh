#!/bin/sh
set -eu
if ! /usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    echo '请先安装 Python 3.9 或更高版本（/usr/bin/python3）。' >&2
    exit 1
fi
exec /usr/bin/python3 -I "$(dirname "$0")/setup_tip.py" "$@"
