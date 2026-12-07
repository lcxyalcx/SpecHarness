#!/usr/bin/env bash
# Build a portable executable for the current macOS or Linux architecture.
set -euo pipefail

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd -- "$repo"

if [[ $# -gt 1 ]]; then
    echo 'Usage: bash packaging/unix/build.sh [output-root]' >&2
    exit 2
fi
case "$(uname -s)" in
    Darwin) platform=macOS ;;
    Linux) platform=Linux ;;
    *) echo 'Run this script on native macOS or Linux.' >&2; exit 2 ;;
esac
case "$(uname -m)" in
    x86_64) arch=x64 ;;
    arm64|aarch64) arch=arm64 ;;
    *) echo 'SpecHarness builds support x86-64 and ARM64.' >&2; exit 2 ;;
esac

build="$(mktemp -d "${TMPDIR:-/tmp}/specharness-build.XXXXXXXX")"
trap 'rm -rf -- "$build"' EXIT
export SOURCE_DATE_EPOCH=1609459200 PYTHONHASHSEED=0
export PYINSTALLER_CONFIG_DIR="$build/cache"
uv venv --python 3.11.16 "$build/env"
python="$build/env/bin/python"
"$python" - "$arch" <<'PY'
import platform
import sys

machine = {"x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine())
if platform.python_implementation() != "CPython" or sys.version_info[:3] != (3, 11, 16):
    raise SystemExit("Build requires CPython 3.11.16.")
if machine != sys.argv[1]:
    raise SystemExit("The interpreter architecture must match the build host.")
PY
uv pip install --python "$python" --constraint packaging/windows/build-requirements.txt \
    hatchling pyinstaller 'jsonschema>=4.23,<5'
version="$("$python" -m hatchling version)"
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Expected a three-part release version, got '$version'." >&2
    exit 2
fi

product="${1:-outputs/product}/SpecHarness-$version"
asset="$product/SpecHarness-$platform-$arch.tar.gz"
if [[ -e "$asset" ]]; then
    echo "Release asset already exists: $asset. Choose another output root to rebuild." >&2
    exit 1
fi
mkdir -p -- "$product"
"$python" -m hatchling build -t wheel -d "$build/wheel"
uv pip install --python "$python" --no-deps "$build/wheel/specharness-$version-py3-none-any.whl"
"$python" -m PyInstaller --clean --noconfirm --noupx --onefile --console \
    --python-option 'X utf8' --name SpecHarness \
    --specpath "$build/spec" --workpath "$build/work" --distpath "$build/dist" \
    --collect-data specharness --copy-metadata specharness \
    --collect-data specagent --collect-data jsonschema --collect-data jsonschema_specifications \
    --hidden-import specharness.compare --hidden-import specharness.lab \
    --hidden-import specharness.lab_live packaging/launch.py
"$python" packaging/bundle.py unix "$build/dist/SpecHarness" "$repo" "$asset"
printf '%s\n' "$asset"
