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
import zipfile
from verify import verify_reproducibility, verify_inputs
from build import source_inputs, prepare

ROOT = Path(__file__).resolve().parents[1]
GROUP = "app.morphe"
ARTIFACT = "libass-jni"
MIN_SDK = 26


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


def write_aar(path, binary):
    """Android library for Maven consumers, built from the native package files."""
    files = {
        "AndroidManifest.xml": (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    package="io.github.itolkien.captionass">\n'
            f'    <uses-sdk android:minSdkVersion="{MIN_SDK}" />\n'
            "</manifest>\n"
        ).encode(),
        "R.txt": b"",
        "classes.jar": binary["caption-ass-bridge.jar"],
        "proguard.txt": binary["consumer-rules.pro"],
    }
    for name, data in binary.items():
        if name.startswith("lib/"):
            files["jni/" + name[len("lib/"):]] = data
        elif name.startswith("licenses/") or name in (
            "LICENSE",
            "LICENSES_THIRD_PARTY.md",
            "DISTRIBUTION.md",
        ):
            files[name] = data
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as output:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            output.writestr(entry, data)


def write_pom(path, version):
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>{GROUP}</groupId>
  <artifactId>{ARTIFACT}</artifactId>
  <version>{version}</version>
  <packaging>aar</packaging>
  <name>libass-jni</name>
  <description>Android JNI bindings for libass. Corresponding source: https://github.com/MorpheApp/libass-jni/releases/tag/v{version}</description>
  <url>https://github.com/MorpheApp/libass-jni</url>
  <licenses>
    <license>
      <name>GNU General Public License v3.0</name>
      <url>https://www.gnu.org/licenses/gpl-3.0.html</url>
    </license>
  </licenses>
  <scm>
    <url>https://github.com/MorpheApp/libass-jni</url>
    <connection>scm:git:https://github.com/MorpheApp/libass-jni.git</connection>
  </scm>
</project>
""")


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
    aar = args.out / f"{ARTIFACT}-{version}.aar"
    write_aar(aar, binary)
    pom = args.out / f"{ARTIFACT}-{version}.pom"
    write_pom(pom, version)
    paths += [aar, pom]
    checksums = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in paths)
    (args.out / "SHA256SUMS").write_text(checksums)
    print(checksums, end="")


if __name__ == "__main__":
    main()
