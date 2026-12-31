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

# Start it with an empty home, so it can't touch the user's login or settings.
home=$(mktemp -d /tmp/gleaner.XXXX)
trap 'rm -rf "$home"' EXIT
HOME=$home TMPDIR=$home QT_QPA_PLATFORM=offscreen "$app/Contents/MacOS/Gleaner" 2> "$home/errors" & pid=$!
sleep 5
kill -0 $pid 2>/dev/null || { cat "$home/errors" >&2; fail "it doesn't start"; }
kill $pid; wait $pid 2>/dev/null || true
# Without a screen Qt has no system font and says how long it looked for one.
if grep -v "^qt.qpa.fonts: Populating font family aliases" "$home/errors" >&2; then fail "errors while starting"; fi
echo "$app $version, $(du -sh "$app" | cut -f1 | tr -d ' ')"
