#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path
from build import source_inputs, prepare

ROOT = Path(__file__).resolve().parents[1]
ABIS = {"arm64-v8a": 183, "armeabi-v7a": 40, "x86": 3, "x86_64": 62}
SYSTEM = {"libc.so", "libm.so", "libdl.so", "libz.so", "libjnigraphics.so"}


def run(*args):
    return subprocess.check_output(args, text=True)


def verify_reproducibility(first, second):
    expected = {
        f"lib/{abi}/{name}"
        for abi in ABIS
        for name in ("libass.so", "libcaption_ass_bridge.so")
    }
    manifests = [
        json.loads((root / "sha256.json").read_text()) for root in (first, second)
    ]
    if any(set(m) != expected for m in manifests):
        raise ValueError("Incomplete native manifest")
    for name in expected:
        hashes = [
            hashlib.sha256((root / name).read_bytes()).hexdigest()
            for root in (first, second)
        ]
        if hashes[0] != hashes[1] or any(
            h != m[name] for h, m in zip(hashes, manifests)
        ):
            raise ValueError(f"Native output differs from build manifest: {name}")


def verify_inputs(*roots):
    for root in roots:
        if json.loads((root / "inputs.json").read_text()) != source_inputs():
            raise ValueError("Build inputs changed; rebuild before packaging")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sdk", type=Path, required=True)
    a = p.parse_args()
    first, second = ROOT / "build/first", ROOT / "build/second"
    verify_reproducibility(first, second)
    verify_inputs(first, second)
    for label, bridge in (("source-first", first), ("source-second", second)):
        dependency = prepare(ROOT / "build" / label)
        for abi in ABIS:
            if (dependency / "jni" / abi / "libass.so").read_bytes() != (bridge / "lib" / abi / "libass.so").read_bytes():
                raise ValueError("Bridge payload differs from its source build")
    results = {}
    headers = list((ROOT / "build/jni").glob("*.h"))
    expected = set(
        re.findall(r"JNICALL\s+(Java_\w+)", "\n".join(f.read_text() for f in headers))
    )
    assert len(expected) == 4, expected
    for abi, machine in ABIS.items():
        libs = list((first / "lib" / abi).glob("*.so"))
        assert len(libs) == 2
        exports = {
            f.name: set(
                re.findall(r"\b(ass_\w+)\b", run("nm", "-D", "--defined-only", str(f)))
            )
            for f in libs
        }
        for f in libs:
            data = f.read_bytes()
            assert int.from_bytes(data[18:20], "little") == machine
            dynamic = run("readelf", "-dW", str(f))
            needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
            assert set(needed) <= SYSTEM | {"libass.so"}, needed
            assert "RPATH" not in dynamic and "RUNPATH" not in dynamic
            assert "TEXTREL" not in dynamic
            code = run("readelf", "-lW", str(f))
            loads = [
                l.split() for l in code.splitlines() if l.strip().startswith("LOAD ")
            ]
            assert all(
                not ("W" in " ".join(l[6:-1]) and "E" in " ".join(l[6:-1]))
                for l in loads
            )
            assert all(int(l[-1], 16) >= 16384 for l in loads)
            if abi in ("arm64-v8a", "x86_64"):
                relro = next(
                    l.split()
                    for l in code.splitlines()
                    if l.strip().startswith("GNU_RELRO ")
                )
                end = int(relro[2], 16) + int(relro[5], 16)
                assert end % 16384 == 0 or any(
                    int(l[2], 16) + int(l[5], 16) == end for l in loads
                ), "RELRO shares writable tail"
            if f.name == "libass.so":
                defined = re.findall(r"^\S*\s+[A-Za-z]\s+(\S+)$",
                                     run("nm", "-D", "--defined-only", str(f)), re.M)
                extra = [name for name in defined if not name.startswith("ass_")]
                assert not extra, f"libass.so exports non-libass symbols: {extra[:10]}"
            if f.name == "libcaption_ass_bridge.so":
                symbols = run("nm", "-D", str(f))
                assert set(re.findall(r"\b(Java_\w+)\b", symbols)) == expected
                used = set(re.findall(r"\bU\s+(ass_\w+)", symbols))
                assert used <= exports["libass.so"], used - exports["libass.so"]
            results[f"{abi}/{f.name}"] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "needed": needed,
            }
    # Exercise ZIP alignment of native-only payload, not an installable APK.
    raw = ROOT / "build/alignment-raw.zip"
    aligned = ROOT / "build/alignment.zip"
    with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_STORED) as z:
        for f in sorted((first / "lib").glob("*/*.so")):
            z.write(f, str(f.relative_to(first)))
    align = a.sdk / "build-tools/36.0.0/zipalign"
    subprocess.run(
        [str(align), "-f", "-P", "16", "4", str(raw), str(aligned)], check=True
    )
    subprocess.run([str(align), "-c", "-P", "16", "4", str(aligned)], check=True)
    (ROOT / "build/verification.json").write_text(
        json.dumps(
            {
                "two_builds_identical": True,
                "full_native_stack_built_from_sources": True,
                "scope": "Two separate build roots on the same host/toolchain; not cross-host proof",
                "native_zip_alignment": True,
                "libraries": results,
            },
            indent=2,
        )
        + "\n"
    )
    print(
        "Four ABIs, JNI exports, native dependency closure, four-ABI LOAD/64-bit RELRO alignment and full-stack two-build identity: PASS"
    )


if __name__ == "__main__":
    main()
