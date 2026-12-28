"""Thin predicted.gg HTTP client shared by bot.py and bind.py.

Only the calls this strategy needs: read the account, read positions, and
place tagged market orders. The API key arrives through the environment
(CT_API_KEY) and is never written to disk or printed.
"""

import itertools
import json
import time
import urllib.error
import urllib.request

BASE_URL = "https://predicted.gg"
_counter = itertools.count(int(time.time()))


class VenueError(RuntimeError):
    def __init__(self, status, body):
        super().__init__(f"predicted.gg HTTP {status}: {body[:300]}")
        self.status = status
        self.body = body


def request(method, path, api_key, payload=None, timeout=45):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    # The venue occasionally truncates a chunked response; a short retry
    # recovers reads, and order placement is idempotent by client_order_id,
    # so retrying a POST with the same body cannot double-fill.
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            body = exc.read().decode(errors="replace")
            if exc.code not in (429, 503):
                raise VenueError(exc.code, body) from exc
            last = VenueError(exc.code, body)
        except Exception as exc:  # IncompleteRead, timeout, reset
            last = exc
        time.sleep(2 * (attempt + 1))
    raise last


def order_tag(commit8):
    """Race tag mf1.<commit8>.<n> with a process-unique counter."""
    return f"mf1.{commit8}.{next(_counter)}"
