#!/usr/bin/env python3
"""Test relinking with modified FriBidi on every ABI, outside release inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess

from native import ABIS, ROOT, check_ndk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, required=True)
    parser.add_argument("--cmake", default="cmake")
    args = parser.parse_args()
    ndk = args.ndk.resolve()
    check_ndk(ndk)
    native = ROOT / "build/source-first"
    src = native / "source/lib_ass/src/main/cpp/libass-cmake/src/fribidi"
    work = ROOT / "build/source-relink"
    copy = work / "fribidi-src"
    shutil.copytree(src, copy, dirs_exist_ok=True, symlinks=True)
    path = copy / "lib/fribidi.c"
    original = "const char *fribidi_version_info =\n"
    content = path.read_text()
    if content.count(original) != 1:
        raise ValueError("Pinned FriBidi version declaration changed")
    # libass.so is linked with --gc-sections, so the marker must be retained.
    marker = '__attribute__((used, retain)) static const char relink_proof[] = "caption-ass-relink-proof";\n'
    path.write_text(content.replace(original, marker + original))
    tools = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    compilers = dict(zip(ABIS, ("aarch64-linux-android23-clang", "armv7a-linux-androideabi23-clang",
                                "i686-linux-android23-clang", "x86_64-linux-android23-clang")))
    results = {}
    for abi in ABIS:
        base = native / abi
        status = base / "libass-cmake/ep_fribidi-prefix/src/ep_fribidi-build/config.status"
        config = shlex.split(subprocess.check_output([str(status), "--config"], text=True))
        config = [a for a in config if not a.startswith(("--prefix=", "--srcdir="))]
        build = work / abi / "fribidi"
        build.mkdir(parents=True, exist_ok=True)
        install = work / abi / "install"
        subprocess.run([str(copy / "configure"), *config, "--prefix=" + str(install),
                        "--srcdir=" + str(copy)], cwd=build, check=True)
        subprocess.run(["make", "SUBDIRS=gen.tab lib", "-j2"], cwd=build, check=True)
        subprocess.run(["make", "SUBDIRS=gen.tab lib", "install"], cwd=build, check=True)
        dep = work / abi / "dependency"
        (dep / "jni" / abi).mkdir(parents=True, exist_ok=True)
        modified = dep / "jni" / abi / "libass.so"
        libraries = [base / "lib" / name for name in (
            "libexpat.a", "libfontconfig.a", "libass.a", "libfribidi.a",
            "libfreetype.a", "libharfbuzz.a", "libunibreak.a")]
        libraries[3] = install / "lib/libfribidi.a"
        command = [str(tools / compilers[abi]), "-shared", "-Wl,-soname,libass.so",
                   "-Wl,-z,max-page-size=16384", "-Wl,--no-undefined",
                   "-Wl,--gc-sections", "-Wl,--icf=safe",
                   "-Wl,--version-script=" + str(native / "source/lib_ass/src/main/cpp/libass.map"),
                   str(base / "CMakeFiles/ass.dir/Ass.c.o"), "-Wl,--whole-archive"]
        subprocess.run(command + [str(p) for p in libraries] + ["-Wl,--no-whole-archive",
                       "-lz", "-lm", "-ldl", "-o", str(modified)], check=True)
        assert b"caption-ass-relink-proof" in modified.read_bytes()
        assert b"caption-ass-relink-proof" not in (native / "jni" / abi / "libass.so").read_bytes()
        shutil.copytree(native / "include", dep / "include", dirs_exist_ok=True)
        bridge = work / abi / "bridge"
        subprocess.run([args.cmake, "-S", str(ROOT), "-B", str(bridge), "-G", "Ninja",
                        "-DCMAKE_BUILD_TYPE=Release", "-DANDROID_PLATFORM=android-26",
                        "-DANDROID_ABI=" + abi, "-DCMAKE_TOOLCHAIN_FILE=" + str(ndk / "build/cmake/android.toolchain.cmake"),
                        "-DASS_ROOT=" + str(dep)], check=True)
        subprocess.run([args.cmake, "--build", str(bridge)], check=True)
        results[abi] = {"modified_fribidi_in_libass": True, "bridge_relinked": True,
                        "runtime_tested": False, "libass_sha256": hashlib.sha256(modified.read_bytes()).hexdigest()}
    (work / "proof.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Modified FriBidi -> libass.so -> bridge relinking: four ABIs PASS")


if __name__ == "__main__":
    main()
