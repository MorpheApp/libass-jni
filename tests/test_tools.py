"""Regression tests for build-input and release verification."""

import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
spec = importlib.util.spec_from_file_location(
    "verify", Path(__file__).parents[1] / "tools/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class LicenseMetadataTest(unittest.TestCase):
    def test_project_and_dependency_licenses_are_separate(self):
        root = Path(__file__).parents[1]
        text = (root / "LICENSE").read_text()
        self.assertIn("GNU GENERAL PUBLIC LICENSE", text)
        self.assertIn("Version 3, 29 June 2007", text)
        self.assertIn("FriBidi", (root / "LICENSES_THIRD_PARTY.md").read_text())
        self.assertFalse((root / "THIRD_PARTY_LICENSES.md").exists())

    def test_source_packaging_includes_consolidated_license(self):
        root = Path(__file__).parents[1]
        spec = importlib.util.spec_from_file_location("package", root / "tools/package.py")
        package = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(package)
        sources = package.collect_sources(root)
        self.assertEqual(sources["bridge/LICENSES_THIRD_PARTY.md"], (root / "LICENSES_THIRD_PARTY.md").read_bytes())
        self.assertEqual(sources["bridge/LICENSE"], (root / "LICENSE").read_bytes())


class ManifestTest(unittest.TestCase):
    def test_tampering_is_not_hidden_by_matching_stale_manifests(self):
        with tempfile.TemporaryDirectory() as directory:
            roots = [Path(directory) / n for n in ("first", "second")]
            for root in roots:
                manifest = {}
                for abi in verify.ABIS:
                    for lib in ("libass.so", "libcaption_ass_bridge.so"):
                        name = f"lib/{abi}/{lib}"
                        path = root / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(b"fixture")
                        manifest[name] = hashlib.sha256(path.read_bytes()).hexdigest()
                (root / "sha256.json").write_text(json.dumps(manifest))
            verify.verify_reproducibility(*roots)
            for root in roots:
                (root / name).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                verify.verify_reproducibility(*roots)
            for root in roots:
                (root / "sha256.json").write_text("{}")
            with self.assertRaises(ValueError):
                verify.verify_reproducibility(*roots)


class BuildInputTest(unittest.TestCase):
    def test_stale_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "inputs.json").write_text(json.dumps(verify.source_inputs()))
            verify.verify_inputs(root)
            (root / "inputs.json").write_text("{}")
            with self.assertRaises(ValueError):
                verify.verify_inputs(root)


class PackagingTest(unittest.TestCase):
    def test_corrupt_source_blocks_packaging(self):
        sys.modules["verify"] = verify
        path = Path(__file__).parents[1] / "tools/package.py"
        spec = importlib.util.spec_from_file_location("package_tool", path)
        package = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(package)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "source.tar.gz"
            archive.write_bytes(b"valid")
            (root / "sources.lock.json").write_text(
                json.dumps(
                    {
                        "library": {
                            "file": archive.name,
                            "sha256": hashlib.sha256(b"valid").hexdigest(),
                        }
                    }
                )
            )
            with patch.object(
                package.subprocess, "check_output", return_value="sources.lock.json\n"
            ):
                package.collect_sources(root)
                archive.write_bytes(b"corrupt")
                with self.assertRaises(ValueError):
                    package.collect_sources(root)


class NativeDependencyTest(unittest.TestCase):
    def test_incomplete_or_tampered_source_build_is_rejected(self):
        import build
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "native-inputs.json").write_text(json.dumps(build.native_inputs()))
            header = root / "include/ass/ass.h"
            header.parent.mkdir(parents=True)
            header.write_text("#define LIBASS_VERSION 0x01705000")
            manifest = {}
            for abi in build.ABIS:
                name = f"jni/{abi}/libass.so"
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_bytes(b"library fixture")
                manifest[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            (root / "native-sha256.json").write_text(json.dumps(manifest))
            build.prepare(root)
            path.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                build.prepare(root)
            (root / "native-sha256.json").write_text("{}")
            with self.assertRaises(ValueError):
                build.prepare(root)


class SourceBuildTest(unittest.TestCase):
    def test_recipe_changes_are_checked_and_idempotent(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "fontconfig.cmake"
            recipe.write_text("--with-pic\n        ${PLATFORM_CONFIGURE_ENV}\nINSTALL_COMMAND make install\n")
            native.normalize_fontconfig(recipe)
            result = recipe.read_text()
            self.assertIn("--sysconfdir=/libass-jni/etc", result)
            native.normalize_fontconfig(recipe)
            self.assertEqual(recipe.read_text(), result)
            recipe.write_text("unrecognized recipe")
            with self.assertRaises(ValueError):
                native.normalize_fontconfig(recipe)

    def test_fribidi_build_skips_only_tools_and_documentation(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "fribidi.cmake"
            recipe.write_text("BUILD_COMMAND make\n    INSTALL_COMMAND make install\n")
            native.normalize_fribidi(recipe)
            result = recipe.read_text()
            self.assertIn('BUILD_COMMAND make "SUBDIRS=gen.tab lib"', result)
            self.assertIn('INSTALL_COMMAND make "SUBDIRS=gen.tab lib" install', result)
            native.normalize_fribidi(recipe)
            self.assertEqual(recipe.read_text(), result)
            recipe.write_text("changed upstream")
            with self.assertRaises(ValueError):
                native.normalize_fribidi(recipe)

    def test_external_cmake_builds_receive_path_mapping(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "CMakeLists.txt"
            recipe.write_text("    -DCMAKE_INSTALL_PREFIX=${CMAKE_BINARY_DIR}\n")
            native.normalize_cmake_flags(recipe)
            result = recipe.read_text()
            self.assertIn('"-DCMAKE_C_FLAGS=${CMAKE_C_FLAGS}"', result)
            self.assertIn('"-DCMAKE_CXX_FLAGS=${CMAKE_CXX_FLAGS}"', result)
            native.normalize_cmake_flags(recipe)
            self.assertEqual(recipe.read_text(), result)
            recipe.write_text("changed recipe")
            with self.assertRaises(ValueError):
                native.normalize_cmake_flags(recipe)

    def test_libass_exports_only_its_api(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "CMakeLists.txt"
            recipe.write_text('target_link_libraries(ass\n        "-Wl,--whole-archive" ass "-Wl,--no-whole-archive"\n        z)')
            native.normalize_libass_link(recipe)
            result = recipe.read_text()
            self.assertIn("--version-script=${CMAKE_CURRENT_SOURCE_DIR}/libass.map", result)
            self.assertIn("global:\n    ass_*;", (Path(directory) / "libass.map").read_text())
            native.normalize_libass_link(recipe)
            self.assertEqual(recipe.read_text(), result)
            recipe.write_text("changed recipe")
            with self.assertRaises(ValueError):
                native.normalize_libass_link(recipe)

    def test_freetype_keeps_only_sfnt_font_modules(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            header = Path(directory) / "ftmodule.h"
            kept = ["autofit_module_class", "tt_driver_class", "cff_driver_class", "psaux_module_class",
                    "psnames_module_class", "pshinter_module_class", "sfnt_module_class",
                    "ft_smooth_renderer_class", "ft_raster1_renderer_class"]
            names = kept + list(native.FREETYPE_UNUSED_MODULES)
            header.write_text("".join(f"FT_USE_MODULE( FT_Module_Class, {n} )\n" for n in names))
            native.normalize_freetype_modules(header)
            result = header.read_text()
            self.assertEqual(result, "".join(f"FT_USE_MODULE( FT_Module_Class, {n} )\n" for n in kept))
            native.normalize_freetype_modules(header)
            self.assertEqual(header.read_text(), result)
            header.write_text("FT_USE_MODULE( FT_Driver_ClassRec, t1_driver_class )\n")
            with self.assertRaises(ValueError):
                native.normalize_freetype_modules(header)

    def test_harfbuzz_is_built_for_size(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "harfbuzz.cmake"
            recipe.write_text("ExternalProject_Add(ep_harfbuzz\n    CMAKE_ARGS ${EXTERNAL_PROJECT_CMAKE_ARGS}\n)\n")
            native.normalize_harfbuzz(recipe)
            result = recipe.read_text()
            self.assertIn("-DHB_NO_DRAW", result)
            self.assertIn("-DCMAKE_CXX_FLAGS_RELEASE=-Os", result)
            self.assertIn("-DHB_BUILD_SUBSET=OFF", result)
            native.normalize_harfbuzz(recipe)
            self.assertEqual(recipe.read_text(), result)
            recipe.write_text("changed recipe")
            with self.assertRaises(ValueError):
                native.normalize_harfbuzz(recipe)

    def test_nasm_objects_do_not_embed_build_root(self):
        import native
        import shutil
        import subprocess
        import tarfile
        nasm = shutil.which("nasm")
        if nasm is None:
            self.skipTest("NASM is required for the native build")
        item = json.loads((native.ROOT / "sources.lock.json").read_text())["libass"]
        with tarfile.open(native.ROOT / item["file"]) as archive:
            member = next(m for m in archive if m.name.endswith("/ltnasm.sh"))
            wrapper = archive.extractfile(member).read()
        with tempfile.TemporaryDirectory() as directory:
            hashes = []
            for name in ("one", "two"):
                root = Path(directory) / name
                source = root / "libass/x86/test.asm"
                source.parent.mkdir(parents=True)
                source.write_text("section .text\nglobal example\nexample: ret\n")
                script = root / "ltnasm.sh"
                script.write_bytes(wrapper)
                native.normalize_nasm(script)
                normalized = script.read_bytes()
                native.normalize_nasm(script)
                self.assertEqual(normalized, script.read_bytes())
                build = root / "build"
                build.mkdir()
                subprocess.run(["sh", str(script), nasm, "-f", "elf64", str(source), "-o", "test.o"],
                               cwd=build, check=True)
                hashes.append(hashlib.sha256((build / "test.o").read_bytes()).hexdigest())
            self.assertEqual(*hashes)

    def test_native_output_is_bound_to_sources_and_recipe(self):
        import native
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("sources.lock.json", "tools/native.py", "tools/restore-sources.py"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture")
            with patch.object(native, "ROOT", root):
                before = native.source_inputs()
                (root / "tools/native.py").write_text("modified")
                self.assertNotEqual(before, native.source_inputs())


if __name__ == "__main__":
    unittest.main()
