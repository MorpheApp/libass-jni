#!/usr/bin/env python3
"""Package versioned binary and corresponding-source archives."""
import argparse
import gzip
import hashlib
import io
import json
import re
from pathlib import Path
import subprocess
import tarfile
from verify import verify_reproducibility, verify_inputs
from build import source_inputs, prepare

ROOT = Path(__file__).resolve().parents[1]


def archive(path, files):
    with path.open("wb") as raw, gzip.GzipFile(
        fileobj=raw, mode="wb", filename="", mtime=0
    ) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as output:
            for name, data in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                entry.mode = 0o644
                output.addfile(entry, io.BytesIO(data))


def collect_sources(root):
    files = {}
    for name in subprocess.check_output(
        ["git", "ls-files"], cwd=root, text=True
    ).splitlines():
        path = root / name
        if path.is_symlink():
            raise ValueError(f"Source symlink not supported: {name}")
        files["bridge/" + name] = path.read_bytes()
    for item in json.loads((root / "sources.lock.json").read_text()).values():
        path = root / item["file"]
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Source archive checksum: {path.name}")
        files["bridge/" + item["file"]] = data
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    version = re.search(r"project\(caption_ass_bridge VERSION ([0-9]+\.[0-9]+\.[0-9]+)", (ROOT / "CMakeLists.txt").read_text()).group(1)
    verify_reproducibility(ROOT / "build/first", ROOT / "build/second")
    verify_inputs(ROOT / "build/first", ROOT / "build/second")
    prepare(ROOT / "build/source-first")
    prepare(ROOT / "build/source-second")
    source = collect_sources(ROOT)
    binary = {}
    for path in (ROOT / "build/first/lib").glob("*/*.so"):
        binary[str(path.relative_to(ROOT / "build/first"))] = path.read_bytes()
    for path in (ROOT / "licenses").rglob("*"):
        if path.is_file():
            binary[str(path.relative_to(ROOT))] = path.read_bytes()
    jar = ROOT / "build/caption-ass-bridge.jar"
    subprocess.run(
        [
            "jar",
            "--create",
            "--date=2026-11-13T00:00:00Z",
            "--file",
            str(jar),
            "-C",
            str(ROOT / "build/classes"),
            "io",
        ],
        check=True,
    )
    binary[jar.name] = jar.read_bytes()
    for name in (
        "LICENSE",
        "LICENSES_THIRD_PARTY.md",
        "DISTRIBUTION.md",
        "consumer-rules.pro",
    ):
        binary[name] = (ROOT / name).read_bytes()
    for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64"):
        path = (
            ROOT
            / "build/first"
            / abi
            / "CMakeFiles/caption_ass_bridge.dir/src/main/c/bridge.c.o"
        )
        source[f"relink-objects/{abi}/bridge.c.o"] = path.read_bytes()
    metadata = {
        "version": version,
        "libass_version": "0.17.5",
        "native_inputs": json.loads((ROOT / "build/source-first/native-inputs.json").read_text()),
        "inputs": source_inputs(),
        "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(binary.items())},
    }
    release = (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode()
    binary["release.json"] = release
    source["release.json"] = release
    args.out.mkdir(parents=True, exist_ok=True)
    paths = [args.out / f"libass-jni-{version}-{kind}.tar.gz" for kind in ("native", "source")]
    for path, files in zip(paths, (binary, source)):
        archive(path, files)
    checksums = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in paths)
    (args.out / "SHA256SUMS").write_text(checksums)
    print(checksums, end="")


if __name__ == "__main__":
    main()
