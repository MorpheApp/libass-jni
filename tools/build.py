#!/usr/bin/env python3
"""Build the JNI bridge against the verified source-built native dependency."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from native import ABIS, check_ndk, source_inputs as native_inputs


def prepare(dep):
    if json.loads((dep / "native-inputs.json").read_text()) != native_inputs():
        raise ValueError("Native inputs changed; rebuild the dependency")
    manifest = json.loads((dep / "native-sha256.json").read_text())
    expected = {f"jni/{abi}/libass.so" for abi in ABIS}
    if set(manifest) != expected:
        raise ValueError("Incomplete native dependency manifest")
    for name, sha in manifest.items():
        if hashlib.sha256((dep / name).read_bytes()).hexdigest() != sha:
            raise ValueError("Native dependency checksum mismatch")
    if "#define LIBASS_VERSION 0x01705000" not in (dep / "include/ass/ass.h").read_text():
        raise ValueError("Use pinned libass 0.17.5 headers")
    return dep


def source_inputs():
    paths = [
        ROOT / "CMakeLists.txt",
        ROOT / "sources.lock.json",
        ROOT / "consumer-rules.pro",
        Path(__file__),
    ]
    paths.extend(p for p in (ROOT / "src").rglob("*") if p.is_file())
    paths.extend(ROOT / p for p in native_inputs() if ROOT / p not in paths)
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ndk", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--native", required=True, type=Path)
    a = p.parse_args()
    check_ndk(a.ndk)
    inputs = source_inputs()
    dep = prepare(a.native.resolve())
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SOURCE_DATE_EPOCH="1794528000", LC_ALL="C", TZ="UTC")
    manifest = {}
    for abi in ABIS:
        build = a.out / abi
        subprocess.run(
            [
                "cmake",
                "-S",
                str(ROOT),
                "-B",
                str(build),
                "-G",
                "Ninja",
                "-DCMAKE_BUILD_TYPE=Release",
                "-DANDROID_PLATFORM=android-26",
                "-DANDROID_ABI=" + abi,
                "-DCMAKE_TOOLCHAIN_FILE="
                + str(a.ndk.resolve() / "build/cmake/android.toolchain.cmake"),
                "-DASS_ROOT=" + str(dep),
            ],
            check=True,
            env=env,
        )
        subprocess.run(
            ["cmake", "--build", str(build), "--parallel", "2"], check=True, env=env
        )
        dest = a.out / "lib" / abi
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(build / "libcaption_ass_bridge.so", dest)
        shutil.copy2(dep / "jni" / abi / "libass.so", dest)
        # libc++_shared.so is not needed by either library: verify.py checks the full dependency closure.
        for f in dest.iterdir():
            manifest[str(f.relative_to(a.out))] = hashlib.sha256(
                f.read_bytes()
            ).hexdigest()
    if inputs != source_inputs():
        raise ValueError("Build inputs changed during compilation")
    (a.out / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    (a.out / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
