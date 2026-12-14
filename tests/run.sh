#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
javac -encoding UTF-8 -d "$D" app/src/main/java/com/ssword/personal/{Docx,FontName}.java tests/CoreTest.java
java -ea -cp "$D" com.ssword.personal.CoreTest "$@"
