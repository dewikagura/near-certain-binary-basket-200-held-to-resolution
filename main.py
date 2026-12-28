#!/usr/bin/env python3
"""Calibrated Binary Basket Week - sandbox entrypoint.

Copies the bind-by-receipt file next to this program into /output so the
grader can verify the predicted.gg agent binding. The live strategy
(bot.py) runs outside the sandbox; nothing here touches the network.
"""
import os
import shutil
import sys


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, "PREDICTED.json")
    if not os.path.isfile(source):
        source = "/bot/PREDICTED.json"
    out_dir = "/output"
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, "PREDICTED" + ".json")
    with open(source, "rb") as fh:
        payload = fh.read()
    with open(dest, "wb") as fh:
        fh.write(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
