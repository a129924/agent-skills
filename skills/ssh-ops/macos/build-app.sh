#!/bin/bash
set -euo pipefail
umask 077

if [[ $# != 3 || $1 != /* || $2 != /* || $3 != /* ]]; then
    echo "Usage: bash build-app.sh /absolute/build-dir /absolute/python3 /absolute/native-codex" >&2
    exit 2
fi

source_dir="$(cd "$(dirname "$0")" && pwd -P)"
build_dir="$1"
mkdir -p "$build_dir"
build_dir="$(cd "$build_dir" && pwd -P)"
case "$build_dir/" in
    "$source_dir/"* ) echo "Choose a private build directory outside the skill source." >&2; exit 2 ;;
esac
app="$build_dir/SSH Session.app"
if [[ -e "$app" || -L "$app" ]]; then
    echo "Choose a new build directory to preserve the existing App." >&2
    exit 2
fi

python="$("$2" -c 'import pathlib, sys; print(pathlib.Path(sys.executable).resolve())')"
launcher="$("$python" -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve(strict=True))' "$3")"
if ! /usr/bin/file -b "$launcher" | /usr/bin/grep -q 'Mach-O'; then
    echo "Use the native Codex executable so Finder does not depend on a shell PATH." >&2
    exit 2
fi
version="$("$launcher" --version)"
xcrun swift build --package-path "$source_dir" --scratch-path "$build_dir/swift" -c release
binaries="$(xcrun swift build --package-path "$source_dir" --scratch-path "$build_dir/swift" -c release --show-bin-path)"
staging="$(mktemp -d "$build_dir/app.XXXXXXXX")"
trap 'rmdir "$staging" 2>/dev/null || true' EXIT
bundle="$staging/SSH Session.app/Contents"
mkdir -p "$bundle/MacOS" "$bundle/Resources/scripts"
cp "$source_dir/Info.plist" "$bundle/Info.plist"
cp "$binaries/BCMissionApp" "$binaries/BCMissionAskpass" "$bundle/MacOS/"
cp "$source_dir"/../scripts/ssh_*.py "$bundle/Resources/scripts/"
"$python" - "$bundle/Resources/runtime.json" "$python" "$launcher" "$version" <<'PY'
import json
import sys
from pathlib import Path

Path(sys.argv[1]).write_text(json.dumps(dict(zip(("python", "launcher", "version"), sys.argv[2:]))))
PY
mv "$staging/SSH Session.app" "$app"
printf '%s\n' "$app"
