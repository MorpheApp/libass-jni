# Distribution

The original bridge and project code are licensed under [GPLv3](LICENSE). Distributing binaries requires GPLv3-compliant Corresponding Source and any applicable Installation Information. Third-party components retain their own licenses.

FriBidi is statically linked into `libass.so` and is licensed under LGPL-2.1-or-later. Linking the JNI bridge dynamically to `libass.so` does not remove those obligations. Other component terms are listed in [LICENSES_THIRD_PARTY.md](LICENSES_THIRD_PARTY.md).

## Release packages

After the builds and checks in the [README](README.md), `tools/package.py --out build/packages` creates:

- `libass-jni-<version>-native.tar.gz`: Java JAR, four-ABI native libraries, consumer rules, licenses and distribution instructions.
- `libass-jni-<version>-source.tar.gz`: bridge sources, all ten locked upstream source archives, build/relink tools, licenses and four-ABI bridge object files.
- `libass-jni-<version>.aar` and `libass-jni-<version>.pom`: the same Java classes, native libraries, consumer rules and licenses as an Android library.
- `SHA256SUMS`: checksums for these files.

A version tag also publishes the AAR to GitHub Packages as `app.morphe:libass-jni:<version>`. The matching source package stays on the GitHub release of that tag.

The version comes from CMake. Both archives contain matching `release.json` metadata. `tests/check_package.py` checks their contents and checksums.

Publish both archives together and keep the matching sources available while distributing binaries. The upstream archives in `vendor/` are excluded from Git and explicitly included by the packager; a repository checkout alone is not the complete source package.

## LGPL obligations

This project uses the source-and-relink route in LGPL-2.1 section 6(a), with equivalent download access under 6(d). Preserve the component notices and license texts, provide the corresponding sources and build/relink materials, and permit users to modify the work for their own use and reverse engineer it to debug those modifications. Download checksums must not become runtime restrictions on modified libraries.

An MPP containing these binaries is also a binary distribution. Provide equivalent access to the matching source package alongside it. Sources need not be embedded in every MPP or APK. Include the required notices and license texts with the distribution; a license dialog does not replace source access. LGPL-2.1 section 6 requires notice that the Library is used and covered by the LGPL. If the work displays copyright notices during execution, include the Library's copyright notice and a reference to its license copy among them. This does not require every application to add a license UI.

GPLv3 section 5(d) requires modified interactive interfaces to display Appropriate Legal Notices, except where the original Program has interactive interfaces that do not display them. This library does not add a license-screen requirement to every application; apply section 5(d) to the covered work and its interfaces.

Private local APK patching is separate from distributing the resulting APK.

## Rebuild and relink

The README builds the locked source graph with NDK r28c (28.2.13676358) and SDK CMake 3.22.1. `tools/native.py` restores the upstream producer recipe and submodules without its Java/Kotlin wrappers. It omits unused tools and configuration installation and normalizes build paths and timestamps. To reduce size, `libass.so` exports only the `ass_*` API so the linker can drop unused code, FreeType is built with only its TrueType/OpenType font drivers, and HarfBuzz is optimized for size without APIs that libass does not call. The adjustments are included in that script.

To modify FriBidi, edit `build/source-first/source/lib_ass/src/main/cpp/libass-cmake/src/fribidi`. The command below demonstrates rebuilding a modified copy, relinking `libass.so` and linking the JNI bridge against it on all four ABIs:

```sh
python tools/relink-test.py --ndk "$ANDROID_NDK_HOME" --cmake "$ANDROID_HOME/cmake/3.22.1/bin/cmake"
```

The test outputs stay outside release inputs. For a replacement library, preserve compatible libass symbols and the `libass.so` SONAME. Build the JNI bridge against it with `-DASS_ROOT` when needed. The normal build checks pinned inputs; modified builds can use CMake directly.

Replace the appropriate native libraries in the consuming APK, align it and sign it with your own key. The bridge performs no runtime library-hash check. A differently signed APK may require a separate installation; the original signing key is not required to build a modified copy. Runtime replacement on Android has not been tested.

## Reproducibility

CI checks byte identity between two complete builds in the same environment. Local and CI release archive hashes differ, so cross-host reproducibility is not established. Host tools and JDK versions are not fully pinned. These checks do not establish pixel equivalence, font fidelity or long-running resource behavior.

Reference: [LGPL-2.1, sections 4–6](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html).
