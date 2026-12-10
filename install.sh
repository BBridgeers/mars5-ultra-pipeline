#!/usr/bin/env bash
# Mars 5 Ultra pipeline installer for macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.sh | bash
#
# Or from a checkout:
#   ./install.sh
#
# The repo is currently private; set MARS5_REPO_URL to a reachable clone URL, or run from a
# checkout. The script installs per-user under ${MARS5_HOME:-$HOME/.mars5}; no sudo.
set -euo pipefail

REPO_URL="${MARS5_REPO_URL:-https://github.com/BBridgeers/mars5-ultra-pipeline.git}"
MARS5_HOME="${MARS5_HOME:-$HOME/.mars5}"
PYTHON="${MARS5_PYTHON:-python3}"
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"

case "$OS" in
  darwin) PLATFORM="macos" ;;
  linux)  PLATFORM="linux" ;;
  *) echo "ERROR: unsupported OS: $OS (Mars 5 Ultra pipeline supports macOS/Linux here; use install.ps1 on Windows)" >&2; exit 2 ;;
esac
case "$ARCH" in
  x86_64|amd64) ARCH_KEY="x86_64" ;;
  arm64|aarch64) ARCH_KEY="aarch64" ;;
  *) echo "ERROR: unsupported architecture: $ARCH" >&2; exit 2 ;;
esac

# Pinned assets and digests from the v0.9.0 / v7.2.0 releases.
if [ "$PLATFORM" = "macos" ] && [ "$ARCH_KEY" = "aarch64" ]; then
  ENCRUST_ASSET="encrust-macos-aarch64.tar.gz"
  ENCRUST_SHA="cacc31cf23a3bd3ddfa9955ad0ca473cc089889f0a1a14552f4e1af6cc179517"
  UV_ASSET="UVtools_osx-arm64_v7.2.0.zip"
  UV_SHA="cf16739397ec83395c86f31a5c4ec5670d45953b7ee72613935cbb72dac0eb16"
elif [ "$PLATFORM" = "macos" ] && [ "$ARCH_KEY" = "x86_64" ]; then
  ENCRUST_ASSET="encrust-macos-x86_64.tar.gz"
  ENCRUST_SHA="3a0b0801f5dd901098e95ad89385e8864db4d01cfa7459b0c386d2fa46bfc8ac"
  UV_ASSET="UVtools_osx-x64_v7.2.0.zip"
  UV_SHA="e04a8f0988b96a3b7d76a4e804d4911ff40d9b8cc7cb9d41d170ac818e8851a9"
elif [ "$PLATFORM" = "linux" ] && [ "$ARCH_KEY" = "x86_64" ]; then
  ENCRUST_ASSET="encrust-linux-x86_64.tar.gz"
  ENCRUST_SHA="7c9ccd7b3ceba52a863179f81bfe0bd9558a6d12f2c66ebae59f4fb7c614c7b1"
  UV_ASSET="UVtools_linux-x64_v7.2.0.zip"
  UV_SHA="99f07743f9065eb197003c3f75aed6901f808622daaf1f534a32fd01f6066b44"
else
  ENCRUST_ASSET="encrust-linux-aarch64.tar.gz"
  ENCRUST_SHA="5cf061f6e8632100d26cbd107e6eea17c97462255183f5d309b0366effbaa7f4"
  UV_ASSET="UVtools_linux-arm64_v7.2.0.zip"
  UV_SHA="791e86238f6fb25c58bcfb8dc99e71b50a6c518e1314bd8fa6d2ffe17cf0df38"
fi

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"; }
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}';
  else shasum -a 256 "$1" | awk '{print $1}'; fi
}
fetch() {
  local url="$1" out="$2" expected="$3"
  say "Download $(basename "$out")"
  curl -fL --retry 3 --connect-timeout 20 -o "$out" "$url"
  local actual; actual="$(sha256 "$out")"
  [ "$actual" = "$expected" ] || die "checksum mismatch for $(basename "$out"): got $actual, expected $expected"
}

need curl
need tar
need unzip
need "$PYTHON"

"$PYTHON" - <<'PY' || die "Python 3.11 or newer is required"
import sys
raise SystemExit(0 if sys.version_info >= (3, 11) else 1)
PY

say "Installing Mars 5 Ultra pipeline into $MARS5_HOME"
mkdir -p "$MARS5_HOME"/{tools/encrust,tools/uvtools,profiles,workspace,bin}
if [ -f ./pyproject.toml ] && [ -d ./mars5 ]; then
  SRC="$(pwd)"
  say "Using checkout: $SRC"
else
  need git
  SRC="$MARS5_HOME/src"
  if [ -d "$SRC/.git" ]; then
    git -C "$SRC" pull --ff-only
  else
    rm -rf "$SRC"
    git clone --depth 1 "$REPO_URL" "$SRC"
  fi
fi

say "Creating Python environment"
if [ ! -x "$MARS5_HOME/venv/bin/python" ]; then
  "$PYTHON" -m venv "$MARS5_HOME/venv"
fi
"$MARS5_HOME/venv/bin/python" -m pip install --upgrade pip wheel >/dev/null
"$MARS5_HOME/venv/bin/python" -m pip install "$SRC"

say "Installing pinned tools"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fetch "https://github.com/vvvlladimir/Encrust/releases/download/v0.9.0/$ENCRUST_ASSET" "$TMP/$ENCRUST_ASSET" "$ENCRUST_SHA"
tar -xzf "$TMP/$ENCRUST_ASSET" -C "$MARS5_HOME/tools/encrust"
ENCRUST_BIN="$(find "$MARS5_HOME/tools/encrust" -type f -name encrust -print -quit)"
[ -n "$ENCRUST_BIN" ] || die "Encrust executable not found after extraction"
chmod +x "$ENCRUST_BIN"

fetch "https://github.com/sn4k3/UVtools/releases/download/v7.2.0/$UV_ASSET" "$TMP/$UV_ASSET" "$UV_SHA"
( cd "$MARS5_HOME/tools/uvtools" && unzip -oq "$TMP/$UV_ASSET" )
UV_BIN="$(find "$MARS5_HOME/tools/uvtools" -type f -name UVtoolsCmd -print -quit)"
[ -n "$UV_BIN" ] || die "UVtoolsCmd not found after extraction"
chmod +x "$UV_BIN"

cp "$SRC/profiles/bench_resin.toml" "$MARS5_HOME/profiles/bench_resin.toml"
MARS5_HOME="$MARS5_HOME" "$MARS5_HOME/venv/bin/python" - <<'PY'
from mars5.resins import ensure_config
from mars5.paths import find_tool
ensure_config()
for name in ("encrust", "uvtools"):
    print(f"{name}: {find_tool(name)}")
PY

if command -v hermes >/dev/null 2>&1; then
  HERMES_SKILLS="${HERMES_HOME:-$HOME/.hermes}/skills"
  mkdir -p "$HERMES_SKILLS"
  rm -rf "$HERMES_SKILLS/mars5-ultra-pipeline"
  cp -R "$SRC/skills/mars5-ultra-pipeline" "$HERMES_SKILLS/"
  say "Hermes skill installed in $HERMES_SKILLS/mars5-ultra-pipeline"
fi

cat <<EOF

Installed.

  MARS5_HOME=$MARS5_HOME
  Add to PATH:  export PATH="$MARS5_HOME/venv/bin:\$PATH"
  Intake GUI:   mars5-intake
  Resin list:   mars5-resin list
  Run job:      mars5-run model.stl --object "..." --resin <name>

Mars 5 Ultra only. No printer contact. Not physically validated.
EOF
