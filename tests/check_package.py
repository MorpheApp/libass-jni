"""Check binary and source archive contents and checksums."""

import hashlib
import json
from pathlib import Path
import sys
import tarfile
import zipfile

root = Path(sys.argv[1])
source_path, = root.glob("libass-jni-*-source.tar.gz")
native_path, = root.glob("libass-jni-*-native.tar.gz")
checksums = {name: sha for sha, name in (line.split() for line in (root / "SHA256SUMS").read_text().splitlines())}
aar_path, = root.glob("libass-jni-*.aar")
pom_path, = root.glob("libass-jni-*.pom")
for path in (source_path, native_path, aar_path, pom_path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == checksums[path.name]
with tarfile.open(source_path) as source:
    names = set(source.getnames())
    assert "bridge/VALIDATION.md" not in names
    assert "bridge/README.md" in names
    assert "bridge/LICENSE" in names
    assert "bridge/THIRD_PARTY_LICENSES.md" not in names
    license_text = source.extractfile("bridge/LICENSES_THIRD_PARTY.md").read()
    gpl_text = source.extractfile("bridge/LICENSE").read()
    assert b"GNU GENERAL PUBLIC LICENSE" in gpl_text
    assert b"Version 3, 29 June 2007" in gpl_text
    lock = json.load(source.extractfile("bridge/sources.lock.json"))
    for item in lock.values():
        data = source.extractfile("bridge/" + item["file"]).read()
        assert hashlib.sha256(data).hexdigest() == item["sha256"]
    assert "bridge/licenses/android-ndk/NOTICE" in names
    assert "bridge/licenses/android-ndk/NOTICE.toolchain" in names
    assert not any("android-ndk-producer/" in n for n in names)
    for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64"):
        assert f"relink-objects/{abi}/bridge.c.o" in names
    for name in (
        "src/main/c/bridge.c",
        "tools/build.py",
        "tools/restore-sources.py",
        "tools/relink-test.py",
        "LICENSES_THIRD_PARTY.md",
        "DISTRIBUTION.md",
    ):
        assert "bridge/" + name in names
    source_release = json.load(source.extractfile("release.json"))
    assert "bridge/tools/native.py" in names
with tarfile.open(native_path) as binary:
    names = set(binary.getnames())
    release = json.load(binary.extractfile("release.json"))
    assert release == source_release
    assert binary.extractfile("LICENSE").read() == gpl_text
    assert "THIRD_PARTY_LICENSES.md" not in names
    assert binary.extractfile("LICENSES_THIRD_PARTY.md").read() == license_text
    for name, sha in release["sha256"].items():
        assert hashlib.sha256(binary.extractfile(name).read()).hexdigest() == sha
    for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64"):
        for lib in ("libass.so", "libcaption_ass_bridge.so"):
            assert f"lib/{abi}/{lib}" in names
    assert "licenses/android-ndk/NOTICE" in names
    assert "licenses/android-ndk/NOTICE.toolchain" in names
    assert not any("android-ndk-producer/" in n for n in names)
    assert {
        "caption-ass-bridge.jar",
        "consumer-rules.pro",
        "licenses/fribidi/COPYING",
    } <= names
    with zipfile.ZipFile(aar_path) as aar:
        aar_names = set(aar.namelist())
        assert {"AndroidManifest.xml", "R.txt", "classes.jar", "proguard.txt"} <= aar_names
        assert aar.read("classes.jar") == binary.extractfile("caption-ass-bridge.jar").read()
        assert aar.read("proguard.txt") == binary.extractfile("consumer-rules.pro").read()
        for name in names:
            if name.startswith("lib/"):
                assert aar.read("jni/" + name[len("lib/"):]) == binary.extractfile(name).read()
            elif name.startswith("licenses/") or name in ("LICENSE", "LICENSES_THIRD_PARTY.md", "DISTRIBUTION.md"):
                assert aar.read(name) == binary.extractfile(name).read()
version = release["version"]
assert aar_path.name == f"libass-jni-{version}.aar"
assert pom_path.name == f"libass-jni-{version}.pom"
pom = pom_path.read_text()
assert f"<version>{version}</version>" in pom and "<packaging>aar</packaging>" in pom
print("Paired source/native packaging: PASS")
