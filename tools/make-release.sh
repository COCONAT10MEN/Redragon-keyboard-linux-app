#!/usr/bin/env bash
# Builds dist/Redragon-Keyboard-<version>-unzip-me.zip from the committed files:
#   Redragon Keyboard <version>/
#     Install (double-click me)   -> install.sh
#     Uninstall                   -> uninstall.sh
#     install.sh, uninstall.sh
#     app/                        the app itself
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
V=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' redragon_kb/__init__.py)
N="Redragon Keyboard $V"
ZIP="dist/Redragon-Keyboard-$V-unzip-me.zip"
rm -rf dist/stage "$ZIP"
mkdir -p "dist/stage/$N/app"
git ls-files -z redragon_kb data LICENSE README.md | xargs -0 cp --parents -t "dist/stage/$N/app"
cp install.sh uninstall.sh "dist/stage/$N/"
cp packaging/Install.desktop "dist/stage/$N/Install.desktop"
cp packaging/Uninstall.desktop "dist/stage/$N/Uninstall.desktop"
chmod +x "dist/stage/$N/"*.sh "dist/stage/$N/"*.desktop "dist/stage/$N/app/data/system-setup.sh"
# Python's zipfile, keeping the executable bits so "Install" can be double-clicked.
python3 -I - "dist/stage" "$N" "$ZIP" <<'PY'
import os, sys, zipfile
stage, name, out = sys.argv[1:]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(os.path.join(stage, name)):
        dirs.sort()
        for f in sorted(files):
            path = os.path.join(root, f)
            info = zipfile.ZipInfo(os.path.relpath(path, stage), date_time=__import__("time").localtime(os.stat(path).st_mtime)[:6])
            info.external_attr = (os.stat(path).st_mode & 0o777 | 0o100000) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as fh:
                z.writestr(info, fh.read())
PY
rm -rf dist/stage
echo "$ZIP"
