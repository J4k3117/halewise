# SPDX-License-Identifier: AGPL-3.0-only

"""Container health check: ``GET /api/system/health`` of the local app (exit 0 = healthy).

Sends ``Host: localhost`` (always allowed by the compose file), so the check works whatever host names
``HALEWISE_ALLOWED_HOSTS`` lists. The endpoint needs no access token.
"""

import json
import os
import sys
import urllib.request

PORT = os.environ.get("HALEWISE_PORT", "8000")
URL = f"http://127.0.0.1:{PORT}/api/system/health"


def main() -> int:
    """Return 0 if the app answers ``status: ok``, else 1."""
    request = urllib.request.Request(URL, headers={"Host": "localhost"})
    try:
        with urllib.request.urlopen(request, timeout=4) as response:
            body = json.load(response)
    except Exception as exc:  # noqa: BLE001 - any failure means unhealthy
        print(f"unhealthy: {exc}", file=sys.stderr)
        return 1
    if body.get("status") != "ok":
        print(f"unhealthy: {body}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
