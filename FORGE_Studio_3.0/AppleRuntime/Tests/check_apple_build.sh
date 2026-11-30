#!/bin/bash
# Must run on macOS with full Xcode installed; this script was not run in Linux.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v xcodebuild >/dev/null || { echo "Xcode required" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcodebuild -list -project FORGE.xcodeproj
xcodebuild -quiet -project FORGE.xcodeproj -scheme FORGE-macOS -configuration Debug -destination 'platform=macOS' -derivedDataPath "$work/mac" CODE_SIGNING_ALLOWED=NO build
echo 'PASS macOS compile-only (signing disabled)'
xcodebuild -quiet -project FORGE.xcodeproj -scheme FORGE-iOS -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath "$work/ios" CODE_SIGNING_ALLOWED=NO build
echo 'PASS iOS Simulator compile-only (signing disabled)'
echo 'Compile-only checks complete. Signing, real device security and functional acceptance are separate.'
