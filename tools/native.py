#!/usr/bin/env python3
"""Build the locked upstream CMake producer, without its Android/Kotlin wrappers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ABIS = ("arm64-v8a", "armeabi-v7a", "x86", "x86_64")
NDK_VERSION = "28.2.13676358"
EPOCH = "1794528000"


def source_inputs():
    paths = ("sources.lock.json", "tools/native.py", "tools/restore-sources.py")
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}


def normalize_fontconfig(recipe):
    # The producer embeds its build prefix in fallback config/cache paths. Those
    # directories do not exist on Android; use stable, equally unavailable paths.
    original = "--with-pic\n        ${PLATFORM_CONFIGURE_ENV}"
    replacement = (
        "--with-pic\n"
        "        --sysconfdir=/libass-jni/etc\n"
        "        --localstatedir=/libass-jni/var\n"
        "        --datarootdir=/libass-jni/share\n"
        "        ${PLATFORM_CONFIGURE_ENV}"
    )
    content = recipe.read_text()
    if replacement not in content:
        if content.count(original) != 1:
            raise ValueError("Pinned Fontconfig recipe changed")
        content = content.replace(original, replacement)
    original_install = "INSTALL_COMMAND make install"
    replacement_install = "INSTALL_COMMAND make -C src install COMMAND make -C fontconfig install COMMAND make install-pkgconfigDATA"
    if replacement_install not in content:
        if content.count(original_install) != 1:
            raise ValueError("Pinned Fontconfig install recipe changed")
        content = content.replace(original_install, replacement_install)
    recipe.write_text(content)


def normalize_fribidi(recipe):
    # Build/install the library, generated tables, headers and pkg-config data.
    # Cross-compiled command-line tools and c2man documentation are not consumed.
    original = "BUILD_COMMAND make\n    INSTALL_COMMAND make install"
    replacement = 'BUILD_COMMAND make "SUBDIRS=gen.tab lib"\n    INSTALL_COMMAND make "SUBDIRS=gen.tab lib" install'
    content = recipe.read_text()
    if replacement in content:
        return
    if content.count(original) != 1:
        raise ValueError("Pinned FriBidi recipe changed")
    recipe.write_text(content.replace(original, replacement))


def normalize_cmake_flags(recipe):
    # The producer forwards flags to autotools, but omits them from the two
    # CMake subprojects. Their debug paths otherwise change the final build ID.
    original = "    -DCMAKE_INSTALL_PREFIX=${CMAKE_BINARY_DIR}\n"
    replacement = original + '    "-DCMAKE_C_FLAGS=${CMAKE_C_FLAGS}"\n    "-DCMAKE_CXX_FLAGS=${CMAKE_CXX_FLAGS}"\n'
    content = recipe.read_text()
    if replacement in content:
        return
    if content.count(original) != 1:
        raise ValueError("Pinned external CMake recipe changed")
    recipe.write_text(content.replace(original, replacement))


def normalize_nasm(wrapper):
    # NASM records its input filename in ELF even without debug information.
    # Assemble relative to the source root, preserving absolute output paths.
    content = wrapper.read_text()
    if "build_root=$PWD" in content:
        return
    replacements = {
        'cmd=""\n': 'source_root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nbuild_root=$PWD\noutput=0\ncmd=""\n',
        '        *) cmd="$cmd $1" ;;': '        -o) cmd="$cmd -o"; output=1 ;;\n        *)\n            arg="$1"\n            if [ "$output" = 1 ]; then\n                case "$arg" in /*) ;; *) arg="$build_root/$arg" ;; esac\n                output=0\n            else\n                case "$arg" in */libass/x86/*.asm) arg="libass/x86/${arg##*/}" ;; esac\n            fi\n            cmd="$cmd $arg" ;;',
        "exec $cmd": 'cd "$source_root" || exit 1\nexec $cmd',
    }
    for original, replacement in replacements.items():
        if content.count(original) != 1:
            raise ValueError("Pinned NASM wrapper changed")
        content = content.replace(original, replacement)
    wrapper.write_text(content)


def check_ndk(ndk):
    if f"Pkg.Revision = {NDK_VERSION}" not in (ndk / "source.properties").read_text():
        raise ValueError(f"Use pinned NDK {NDK_VERSION} (r28c)")


def build(ndk, out, cmake, jobs):
    check_ndk(ndk)
    inputs = source_inputs()
    if (out / "native-inputs.json").exists():
        if json.loads((out / "native-inputs.json").read_text()) != inputs:
            raise ValueError("Native inputs changed; use a clean output directory")
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SOURCE_DATE_EPOCH=EPOCH, LC_ALL="C", TZ="UTC", NOCONFIGURE="1")
    src = out / "source"
    if not (src / ".prepared").exists():
        if src.exists():
            raise ValueError("Incomplete native preparation; use a clean output directory")
        subprocess.run([sys.executable, str(ROOT / "tools/fetch-sources.py")], check=True)
        subprocess.run([sys.executable, str(ROOT / "tools/restore-sources.py"), str(src)], check=True)
        producer = src / "lib_ass/src/main/cpp/libass-cmake"
        normalize_fontconfig(producer / "cmake/fontconfig.cmake")
        normalize_fribidi(producer / "cmake/fribidi.cmake")
        normalize_cmake_flags(producer / "CMakeLists.txt")
        normalize_nasm(producer / "src/ass/ltnasm.sh")
        for name, script in (("unibreak", "autogen.sh"), ("fribidi", "autogen.sh"),
                             ("fontconfig", "autogen.sh"), ("ass", "autogen.sh"),
                             ("expat/expat", "buildconf.sh")):
            subprocess.run(["sh", "./" + script], cwd=producer / "src" / name, env=env, check=True)
        # Equal mtimes keep autotools from regenerating files in ABI builds.
        for path in sorted(src.rglob("*")):
            if not path.is_symlink():
                os.utime(path, (int(EPOCH), int(EPOCH)))
        (src / ".prepared").write_text(json.dumps(inputs, sort_keys=True))
    elif json.loads((src / ".prepared").read_text()) != inputs:
        raise ValueError("Prepared native sources are stale")
    source = src / "lib_ass/src/main/cpp"
    for abi in ABIS:
        target = out / abi
        flags = f"-ffile-prefix-map={src}=/src -ffile-prefix-map={out}=/build -ffile-prefix-map={ndk}=/ndk"
        subprocess.run([
            str(cmake), "-S", str(source), "-B", str(target), "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release", "-DANDROID_PLATFORM=android-23",
            "-DANDROID_ABI=" + abi, "-DANDROID_STL=c++_shared",
            "-DCMAKE_TOOLCHAIN_FILE=" + str(ndk / "build/cmake/android.toolchain.cmake"),
            "-DCMAKE_C_FLAGS=" + flags, "-DCMAKE_CXX_FLAGS=" + flags,
            "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,relro -Wl,-z,now",
        ], env=env, check=True)
        build_env = dict(env, MAKEFLAGS=f"-j{jobs}")
        subprocess.run([str(cmake), "--build", str(target), "--parallel", str(jobs)], env=build_env, check=True)
        dest = out / "jni" / abi
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip"),
                        "--strip-unneeded", "-o", str(dest / "libass.so"), str(target / "libass.so")], check=True)
    headers = out / "include/ass"
    headers.mkdir(parents=True, exist_ok=True)
    for name in ("ass.h", "ass_types.h"):
        shutil.copy2(source / "libass-cmake/src/ass/libass" / name, headers / name)
    if inputs != source_inputs():
        raise ValueError("Native inputs changed during compilation")
    manifest = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((out / "jni").glob("*/*.so"))}
    (out / "native-sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (out / "native-inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cmake", type=Path, default=Path(shutil.which("cmake") or "cmake"))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.jobs <= 32:
        parser.error("--jobs must be between 1 and 32")
    build(args.ndk.resolve(), args.out.resolve(), args.cmake.resolve(), args.jobs)


if __name__ == "__main__":
    main()
