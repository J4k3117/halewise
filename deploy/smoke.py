#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Smoke test of a running Halewise installation (standard library only).

Checks health (optionally the expected commit), the module list, the frontend and one write path: record a body
weight and delete it again.

    python3 deploy/smoke.py --url http://localhost:8000 [--expect-commit SHA] [--host halewise.lan] [--timeout 120]

With ``HALEWISE_ACCESS_TOKEN`` in the environment (or ``--access-token``) every request carries it as a bearer token.
Exit code 0 means everything works.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any


class Client:
    """Tiny JSON client for the Halewise API."""

    def __init__(self, url: str, host: str | None, token: str | None) -> None:
        self.url = url.rstrip("/")
        self.headers = {"Host": host or "localhost"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def request(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        """Send a request and return status and parsed body (text for non-JSON)."""
        data = json.dumps(body).encode() if body is not None else None
        headers = {**self.headers, "X-Halewise": "1"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read().decode()
                status = response.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read().decode(), exc.code
        try:
            return status, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return status, raw


def check(condition: bool, message: str) -> None:
    """Print a result line; exit on failure."""
    print(("ok   " if condition else "FAIL ") + message)
    if not condition:
        raise SystemExit(1)


def main() -> int:
    """Run the smoke test."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--host", help="Host header (default: localhost)")
    parser.add_argument("--access-token", default=os.environ.get("HALEWISE_ACCESS_TOKEN"))
    parser.add_argument("--expect-commit", help="fail unless /api/system/health reports this commit")
    parser.add_argument("--timeout", type=float, default=120.0, help="seconds to wait for a healthy app")
    args = parser.parse_args()
    client = Client(args.url, args.host, args.access_token)

    deadline = time.monotonic() + args.timeout
    health: Any = None
    while time.monotonic() < deadline:
        try:
            status, health = client.request("GET", "/api/system/health")
            if status == 200 and isinstance(health, dict) and health.get("status") == "ok":
                break
        except OSError:
            pass
        time.sleep(2)
    check(isinstance(health, dict) and health.get("status") == "ok", f"health: {health}")
    if args.expect_commit:
        commit = (health.get("build") or {}).get("commit")
        check(commit == args.expect_commit, f"running commit {commit} == {args.expect_commit}")

    status, capabilities = client.request("GET", "/api/system/capabilities")
    check(status == 200 and "body" in capabilities.get("modules", []), "capabilities list the modules")

    status, page = client.request("GET", "/")
    check(status == 200 and "<div id=\"root\"" in str(page), "frontend is served")

    status, created = client.request("POST", "/api/body/weights", {"weightKg": 99.9, "note": "smoke test"})
    check(status == 201 and isinstance(created, dict), "record a weight")
    status, _ = client.request("DELETE", f"/api/body/weights/{created['id']}")
    check(status == 204, "delete the weight again")
    print("smoke: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
