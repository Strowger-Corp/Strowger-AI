#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Volta manages Node + pnpm versions automatically via package.json "volta" key.
# No manual version switching needed.

NODE_VER="$(node -v 2>/dev/null || true)"
echo "[run-poc] Node version: ${NODE_VER}"
echo "[run-poc] pnpm version: $(pnpm -v 2>/dev/null || echo 'NOT FOUND')"

echo "[run-poc] installing local-server deps..."
(cd "${ROOT_DIR}/local-server" && pnpm install --frozen-lockfile)

echo "[run-poc] installing local-client-test deps..."
(cd "${ROOT_DIR}/local-client-test" && pnpm install --frozen-lockfile)

echo "[run-poc] building local-server..."
(cd "${ROOT_DIR}/local-server" && pnpm run build)

echo "[run-poc] running local-client-test..."
(cd "${ROOT_DIR}/local-client-test" && MCP_DEBUG=1 pnpm run test:poc)
