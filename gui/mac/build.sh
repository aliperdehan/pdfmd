#!/bin/zsh
# Build Colophon.app (needs only the Command Line Tools). Output: build.noindex/Colophon.app
# (build.noindex: Spotlight and LaunchServices skip a folder with that suffix, so the build output is not a second "Colophon" next to the installed copy.)
#   ./build.sh            build only (nothing is launched)
#   ./build.sh --install  also copies the app to ~/Applications
# Test headless first:  .build/release/pdfmdedit --bench --mb 10   and   build.noindex/Colophon.app/Contents/MacOS/pdfmdedit --smoke FILE.md
set -e
cd "$(dirname "$0")"
VERSION=$(sed -n 's/^let appVersion = "\(.*\)"/\1/p' Sources/Settings/Settings.swift)
swift build -c release
APP=build.noindex/Colophon.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp .build/release/pdfmdedit "$APP/Contents/MacOS/pdfmdedit"
rsync -a --exclude node_modules --exclude demo --exclude tools --exclude "*.md" --exclude "*.py" --exclude .gitignore --exclude __pycache__ --exclude build.sh --exclude "package*.json" --exclude entry.js --exclude worker-entry.js ../web/ "$APP/Contents/Resources/web/"   # the web studio's page (pdfmd ships it too, as the package pdfmd_web)
cp ../../lib/pdfmd_serve/formats.json "$APP/Contents/Resources/formats.json"   # the export table, the same as the server's
cp Resources/pdfmd.icns "$APP/Contents/Resources/pdfmd.icns"
cp Resources/colophon "$APP/Contents/Resources/colophon"   # the command line: ln -s it into a folder on the PATH
chmod +x "$APP/Contents/Resources/colophon"   # made by ../../scripts/build_brand.py --render
sed "s/@VERSION@/$VERSION/" Resources/Info.plist > "$APP/Contents/Info.plist"
for icon in $(sed -n 's:.*<key>CFBundleTypeIconFile</key><string>\(.*\)</string>.*:\1:p' Resources/Info.plist | sort -u); do cp "Resources/filetypes/$icon.icns" "$APP/Contents/Resources/$icon.icns"; done
./preview.sh "$APP" "$VERSION"   # the preview at the space bar; signed before the app around it
codesign --force --sign - "$APP"
echo "built $APP ($VERSION)"

if [[ "$1" == "--install" ]]; then
    DEST="$HOME/Applications"
    mkdir -p "$DEST"
    rm -rf "$DEST/pdfmdedit.app"   # the app's name before it was called Colophon (same bundle id: two copies would fight over Open With)
    rm -rf "$DEST/Colophon.app"
    cp -R "$APP" "$DEST/Colophon.app"
    /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$DEST/Colophon.app"   # the file types
    pluginkit -a "$DEST/Colophon.app/Contents/PlugIns/ColophonPreview.appex"   # the preview at the space bar; macOS takes it only after the app is registered
    echo "installed $DEST/Colophon.app (not started)"
    echo "command line: ln -s \"$DEST/Colophon.app/Contents/Resources/colophon\" ~/.local/bin/colophon   (colophon help)"
fi
