#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Setup fnm (Fast Node Manager) if available
if command -v fnm &>/dev/null; then
  eval "$(fnm env)"
elif [ -x "${HOME}/.local/bin/fnm" ]; then
  export PATH="${HOME}/.local/bin:${PATH}"
  eval "$(fnm env)"
fi

NODE_VER="$(node -v 2>/dev/null || true)"
echo "[run-poc] Node version: ${NODE_VER}"

if [ ! -d "${ROOT_DIR}/local-server/node_modules" ]; then
  echo "[run-poc] installing local-server deps..."
  (cd "${ROOT_DIR}/local-server" && npm install)
fi

if [ ! -d "${ROOT_DIR}/local-client-test/node_modules" ]; then
  echo "[run-poc] installing local-client-test deps..."
  (cd "${ROOT_DIR}/local-client-test" && npm install)
fi

echo "[run-poc] building local-server..."
(cd "${ROOT_DIR}/local-server" && npm run build)

echo "[run-poc] running local-client-test..."
(cd "${ROOT_DIR}/local-client-test" && MCP_DEBUG=1 node src/test-poc.mjs)
