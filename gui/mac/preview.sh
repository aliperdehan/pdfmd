#!/bin/bash
# Build the preview at the space bar into an app:  ./preview.sh PATH/Colophon.app VERSION
# An app extension without Xcode: the entry point is Foundation's, the rest is a sandboxed bundle in Contents/PlugIns. build.sh calls this before it signs the app.
set -euo pipefail
app=$(cd "$1" && pwd); version=$2
cd "$(dirname "$0")"
bundle="$app/Contents/PlugIns/ColophonPreview.appex"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources/web/js"
swiftc -O -module-name ColophonPreview -target "$(uname -m)-apple-macos13.0" -application-extension -parse-as-library -Xlinker -e -Xlinker _NSExtensionMain \
    Preview/PreviewController.swift Sources/Preview/PreviewPage.swift -o "$bundle/Contents/MacOS/ColophonPreview"
sed "s/@VERSION@/$version/" Preview/Info.plist > "$bundle/Contents/Info.plist"
for part in preview syntax themes; do rsync -a --delete "../web/$part/" "$bundle/Contents/Resources/web/$part/"; done
cp ../web/js/colours.js "$bundle/Contents/Resources/web/js/colours.js"
codesign --force --sign - --entitlements Preview/ColophonPreview.entitlements "$bundle"
