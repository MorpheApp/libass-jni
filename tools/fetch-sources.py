#!/usr/bin/env python3
"""Fetch only the locked public source archives; retain them for binary distribution."""
import hashlib, json, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for name, item in json.loads((ROOT / "sources.lock.json").read_text()).items():
    p = ROOT / item["file"]
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        with urllib.request.urlopen(item["url"], timeout=60) as response:
            data = response.read(item["bytes"] + 1)
        if (
            len(data) != item["bytes"]
            or hashlib.sha256(data).hexdigest() != item["sha256"]
        ):
            raise ValueError(name)
        p.write_bytes(data)
    if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(name)
    print(name, "verified")
