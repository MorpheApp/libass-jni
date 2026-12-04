# Licenses

## Native dependencies

The bridge uses the public libass API. The peerless Java/Kotlin wrappers, JNI implementation and GPU atlas are not included.

`sources.lock.json` records upstream revisions and archive checksums. Original license and copyright notices are retained in `licenses/` and the corresponding-source archives.

| Component | Applicable terms |
|---|---|
| libass-android / libass-cmake glue | MIT |
| libass | ISC |
| FriBidi | LGPL-2.1-or-later |
| FreeType | FreeType License (FTL); GPLv2 is the unselected alternative |
| HarfBuzz | Its permissive COPYING terms |
| Fontconfig | Its permissive COPYING terms |
| Expat | MIT |
| libunibreak | zlib-style |
| dlg | Its LICENSE terms |
| Android NDK runtime pieces | Applicable NDK notices |

FriBidi is statically linked into `libass.so`; its LGPL obligations remain applicable alongside the project's GPLv3 and the build glue's MIT license. See [distribution requirements](DISTRIBUTION.md).

Portions of this software are copyright © The FreeType Project (www.freetype.org). All rights reserved. Exact copyright notices and years are retained in the license and source files.

Applicable NDK notices are retained in `licenses/android-ndk/`.

No runtime fonts are bundled, and Android system fonts are not redistributed. Upstream source archives retain their test assets and licenses. Distributors must obtain permission for any additional fonts they supply.
