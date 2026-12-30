"""Thin predicted.gg HTTP client shared by bot.py and bind.py.

Transport is a fresh curl process per request: the venue edge
truncates chunked responses on long-lived Python HTTP connections
(http.client.IncompleteRead killed the first aggressive build runs
after a handful of orders), while curl --http1.1 reads the same
responses reliably. Only the calls this strategy needs are wrapped:
read the account, read positions, place tagged market orders. The
API key arrives through the environment (CT_API_KEY), is passed to
curl as a header argument, and is never written to disk or printed.
"""

import itertools
import json
import subprocess
import time

BASE_URL = "https://predicted.gg"
_counter = itertools.count(int(time.time()))


class VenueError(RuntimeError):
    def __init__(self, status, body):
        super().__init__(f"predicted.gg HTTP {status}: {body[:300]}")
        self.status = status
        self.body = body


def request(method, path, api_key, payload=None, timeout=45):
    """Send one JSON request and return the decoded response body.

    Retries transport failures and 429/503 with the identical body:
    order placement is idempotent by client_order_id, so a retried
    POST cannot double-fill even if the first attempt was accepted
    and only its response was lost.
    """
    command = ["curl", "-sS", "--http1.1", "-m", str(timeout),
               "-X", method, "-H", f"Authorization: Bearer {api_key}"]
    if payload is not None:
        command += ["-H", "Content-Type: application/json",
                    "-d", json.dumps(payload)]
    command += ["-w", "\n%{http_code}", BASE_URL + path]
    last = None
    for attempt in range(4):
        try:
            raw = subprocess.check_output(
                command, stderr=subprocess.STDOUT).decode("utf-8")
        except subprocess.CalledProcessError as failure:
            last = VenueError(0, failure.output.decode(
                "utf-8", "replace").strip())
            time.sleep(2 * (attempt + 1))
            continue
        body, _, code = raw.rpartition("\n")
        status = int(code) if code.strip().isdigit() else 0
        if 200 <= status < 300:  # order placement answers 202
            return json.loads(body)
        last = VenueError(status, body)
        if status not in (429, 503):
            raise last
        time.sleep(3 * (attempt + 1))
    raise last


def order_tag(commit8):
    """Race tag mf1.<commit8>.<n>, unique across rapid restarts."""
    stamp = int(time.time() * 1000) % 100_000_000
    return f"mf1.{commit8}.{stamp}{next(_counter) % 1000:03d}"
