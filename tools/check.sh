#!/usr/bin/env bash
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
: "${ANDROID_HOME:?Set ANDROID_HOME}"
mkdir -p "$project/build/classes" "$project/build/jni"
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -I "$project/src/main/c" "$project/tests/limits_test.c" -o "$project/build/limits-test"
ASAN_OPTIONS=detect_leaks=0 "$project/build/limits-test"
javac_path=$(readlink -f "$(command -v javac)")
jdk=$(dirname "$(dirname "$javac_path")")
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -ffunction-sections -fdata-sections -Wl,--gc-sections \
    -I "$project/tests" -I "$jdk/include" -I "$jdk/include/linux" \
    -I "$project/build/source-first/include" "$project/tests/compositor_test.c" -o "$project/build/compositor-test"
ASAN_OPTIONS=detect_leaks=0 "$project/build/compositor-test"

javac --release 11 -cp "$ANDROID_HOME/platforms/android-36/android.jar" -d "$project/build/classes" -h "$project/build/jni" "$project/src/main/java/io/github/itolkien/captionass/AssSession.java" "$project/tests/ApiTest.java"
java -ea -cp "$project/build/classes:$ANDROID_HOME/platforms/android-36/android.jar" ApiTest
python -m unittest discover -s "$project/tests" -p "test_*.py"
python "$project/tools/verify.py" --sdk "$ANDROID_HOME"
