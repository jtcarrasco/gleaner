#!/bin/bash
# Build dist/Gleaner.app and check the result. Needs an Apple Silicon Mac and
# the environment from the README, plus: pip install pyinstaller
set -euo pipefail
cd "$(dirname "$0")/.."
python=.venv/bin/python
app=dist/Gleaner.app

mkdir -p build
$python macos/icon.py build/Gleaner.icns
$python -m PyInstaller --noconfirm --log-level WARN macos/Gleaner.spec

fail() { echo "FAILED: $1" >&2; exit 1; }
value() { /usr/libexec/PlistBuddy -c "Print :$1" "$app/Contents/Info.plist"; }
version=$($python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
[ "$(value CFBundleIdentifier)" = com.jtcarrasco.Gleaner ] || fail "bundle id"
[ "$(value CFBundleShortVersionString)" = "$version" ] || fail "version"
[ "$(value LSMinimumSystemVersion)" = 13.0 ] || fail "minimum macOS"
[ -n "$(value NSLocalNetworkUsageDescription)" ] || fail "local network text"
[ "$(lipo -archs "$app/Contents/MacOS/Gleaner")" = arm64 ] || fail "architecture"
codesign --verify --deep --strict "$app" || fail "signature"
echo "$app $version, $(du -sh "$app" | cut -f1 | tr -d ' ')"
