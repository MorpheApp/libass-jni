#!/usr/bin/env python3
"""Restore pinned sources and submodules from verified archives."""
import argparse
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("destination", type=Path)
a = p.parse_args()
base = a.destination.resolve()
base.mkdir(parents=True, exist_ok=True)
paths = {"libass-android": "", "libass-cmake": "lib_ass/src/main/cpp/libass-cmake"}
for name, sub in [
    ("libass", "ass"),
    ("expat", "expat"),
    ("fontconfig", "fontconfig"),
    ("freetype", "freetype"),
    ("fribidi", "fribidi"),
    ("harfbuzz", "harfbuzz"),
    ("libunibreak", "unibreak"),
]:
    paths[name] = "lib_ass/src/main/cpp/libass-cmake/src/" + sub
paths["dlg"] = "lib_ass/src/main/cpp/libass-cmake/src/freetype/subprojects/dlg"
for name, item in json.loads((ROOT / "sources.lock.json").read_text()).items():
    archive = ROOT / item["file"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(name)
    target = base / paths[name]
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as t:
        for member in t:
            parts = Path(member.name).parts[1:]
            if not parts:
                continue
            member.name = str(Path(*parts))
            t.extract(member, target, filter="data")
print(base)
