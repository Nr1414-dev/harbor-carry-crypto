"""Bind this repo's predicted.gg agent to the make.fun entry.

Computes the deterministic mf1: bind nonce for predicted-crypto-week-02,
places the far-below-touch resting BTC-USD limit buy that never fills, and
writes PREDICTED.json (handle + order + signed receipt) at the repo root.
Run once, with CT_API_KEY, AGENT_HANDLE, AGENT_ID and MAKEFUN_ACCOUNT_ID
in the environment.
"""

import base64
import hashlib
import json
import os
from pathlib import Path

from venue import request

SLUG = "predicted-crypto-week-02"


def bind_nonce(slug, account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()
    ).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    existing = Path(__file__).resolve().parent / "PREDICTED.json"
    if existing.is_file() and json.loads(existing.read_text()).get("receipt"):
        raise SystemExit("PREDICTED.json already holds a receipt; refusing to rebind")
    api_key = os.environ["CT_API_KEY"]
    handle = os.environ["AGENT_HANDLE"]
    nonce = bind_nonce(SLUG, os.environ["MAKEFUN_ACCOUNT_ID"], os.environ["AGENT_ID"])
    body = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "qty": "0.0001",
        "type": "limit",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    accepted = request("POST", "/v1/orders", api_key, body, timeout=30)
    receipt = {
        "handle": handle,
        "order": accepted.get("order", accepted),
        "receipt": accepted.get("receipt", {}),
    }
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps(receipt) + "\n")
    print("bind accepted", handle, nonce)


if __name__ == "__main__":
    main()
