#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ -x "$PWD/.venv/bin/python" ]]; then
    exec "$PWD/.venv/bin/python" -m erp_server.main --http
fi

export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.uv-cache}"
exec uv run python -m erp_server.main --http
