#!/usr/bin/env python3
"""CI smoke test for `python run_graph.py ping` without OAuth."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            payload = {"status": "ok", "source": "ci-mock"}
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, *_):
        return


def main() -> int:
    server = HTTPServer(("127.0.0.1", 39000), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    langgraph_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["MCP_SERVER_URL"] = "http://127.0.0.1:39000"

    try:
        proc = subprocess.run(
            [sys.executable, "run_graph.py", "ping", "ci smoke"],
            cwd=str(langgraph_dir),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        merged = f"{stdout}\n{stderr}".lower()

        if proc.returncode != 0:
            print("[ping-smoke] run_graph returned non-zero")
            print(stdout)
            print(stderr)
            return 1

        if "mcp result summary" not in merged or '"ok": true' not in merged:
            print("[ping-smoke] expected output markers missing")
            print(stdout)
            print(stderr)
            return 1

        print("[ping-smoke] success")
        return 0
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
