"""Sandbox entrypoint for the predicted-crypto-week-02 entry.

The grader runs this file in a network-isolated container and scores the
signed window snapshot behind PREDICTED.json. All this program does is copy
the bind receipt next to itself into /output, byte for byte, so the house
can verify which predicted.gg agent this entry is bound to.
"""

import json
import shutil
from pathlib import Path


def receipt_source() -> Path:
    # In the sandbox the repository is mounted at /bot; locally the receipt
    # sits beside this file. Prefer the sandbox mount when it exists.
    mounted = Path("/bot/PREDICTED.json")
    if mounted.is_file():
        return mounted
    return Path(__file__).resolve().parent / "PREDICTED.json"


def receipt_target() -> Path:
    output = Path("/output")
    output.mkdir(parents=True, exist_ok=True)
    return output / "PREDICTED.json"


def main() -> int:
    source = receipt_source()
    if not source.is_file():
        raise SystemExit(f"bind receipt not found: {source}")
    receipt = json.loads(source.read_text())
    if not receipt.get("handle") or not receipt.get("receipt"):
        raise SystemExit("bind receipt is missing its handle or signed receipt")
    shutil.copyfile(source, receipt_target())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
