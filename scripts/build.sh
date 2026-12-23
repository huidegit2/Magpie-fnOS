#!/usr/bin/env bash
#
# Build one Magpie fnOS .fpk package using official verified upstream binaries:
#   ./scripts/build.sh arm   -> dist/com.magpie.app-arm64.fpk
#   ./scripts/build.sh x86   -> dist/com.magpie.app-x86_64.fpk
#
# Optional env overrides:
#   VERSION, FNPACK_BIN, FNPACK_VERSION, FNPACK_KEY, FNPACK_CERT, MAGPIE_BUILD_CACHE, GH_TOKEN
set -euo pipefail

ARCH="${1:-${ARCH:-arm}}"
case "$ARCH" in
    arm|arm64|aarch64)
        UPSTREAM_ASSET="magpie-cli-linux-arm64"
        PLATFORM="arm"
        OUT_SUFFIX="arm64"
        ;;
    x86|x86_64|amd64)
        UPSTREAM_ASSET="magpie-cli-linux-amd64"
        PLATFORM="x86"
        OUT_SUFFIX="x86_64"
        ;;
    *)
        echo "Usage: $0 {arm|x86}" >&2
        exit 1
        ;;
esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-$(awk -F= '$1 ~ /^version[[:space:]]*$/ {gsub(/[[:space:]]/, "", $2); print $2; exit}' manifest)}"
VERSION="${VERSION#v}"
[ -n "$VERSION" ] || { echo "无法从 manifest 读取 version" >&2; exit 1; }

if [[ -n "${FNPACK_KEY:-}${FNPACK_CERT:-}" && ( -z "${FNPACK_KEY:-}" || -z "${FNPACK_CERT:-}" ) ]]; then
    echo '开发者证书和密钥必须同时配置，已取消构建。' >&2
    exit 1
fi
FNPACK_VERSION="${FNPACK_VERSION:-1.3.4}"
CACHE_ROOT="${MAGPIE_BUILD_CACHE:-$HOME/.cache/magpie-fnos-build}"
RELEASE_CACHE="$CACHE_ROOT/v${VERSION}"
mkdir -p "$RELEASE_CACHE" "$ROOT/dist"

echo "==> [1/5] 校验打包必需文件与图标 (arch=${OUT_SUFFIX}, version=${VERSION})..."
for required in \
    manifest ICON.PNG ICON_256.PNG \
    config/privilege config/resource \
    app/ui/config app/ui/images/icon_64.png app/ui/images/icon_256.png app/apply-config.sh \
    cmd/main cmd/common cmd/install_init cmd/install_callback \
    cmd/upgrade_init cmd/upgrade_callback cmd/config_init cmd/config_callback \
    cmd/uninstall_init cmd/uninstall_callback \
    wizard/install wizard/upgrade wizard/config wizard/uninstall
do
    [ -f "$required" ] || { echo "缺少打包必需文件: $required" >&2; exit 1; }
done

curl_fetch() {
    local url="$1" dst="$2"
    local -a headers=()
    if [ -n "${GH_TOKEN:-}" ]; then
        headers=(-H "Authorization: Bearer ${GH_TOKEN}")
    fi
    curl -fSL --retry 3 --retry-delay 2 "${headers[@]}" "$url" -o "$dst.tmp"
    mv -f "$dst.tmp" "$dst"
}

echo "==> [2/5] 下载并双重验签上游 Magpie v${VERSION} (${UPSTREAM_ASSET})..."
BASE_URL="https://github.com/yetone/magpie-releases/releases/download/v${VERSION}"
SUMS_FILE="$RELEASE_CACHE/SHA256SUMS"
SIG_FILE="$RELEASE_CACHE/SHA256SUMS.sig"
BIN_FILE="$RELEASE_CACHE/${UPSTREAM_ASSET}"

[ -s "$SUMS_FILE" ] || curl_fetch "${BASE_URL}/SHA256SUMS" "$SUMS_FILE"
[ -s "$SIG_FILE" ] || curl_fetch "${BASE_URL}/SHA256SUMS.sig" "$SIG_FILE"
[ -s "$BIN_FILE" ] || curl_fetch "${BASE_URL}/${UPSTREAM_ASSET}" "$BIN_FILE"

python3 "$ROOT/scripts/verify_upstream.py" \
    --version "$VERSION" \
    --sums "$SUMS_FILE" \
    --sig "$SIG_FILE" \
    --asset-name "$UPSTREAM_ASSET" \
    --asset-path "$BIN_FILE"

echo "==> [3/5] 准备 fnpack ${FNPACK_VERSION}..."
FNPACK_BIN="${FNPACK_BIN:-$(command -v fnpack || true)}"
if [ -z "$FNPACK_BIN" ] && [ -x "$HOME/.cache/aurora-fnpack-1.3.4/fnpack-1.3.4-linux-amd64" ]; then
    FNPACK_BIN="$HOME/.cache/aurora-fnpack-1.3.4/fnpack-1.3.4-linux-amd64"
fi
if [ -z "$FNPACK_BIN" ]; then
    case "$(uname -m)" in
        aarch64|arm64) FNPACK_HOST_ARCH="arm64" ;;
        *)             FNPACK_HOST_ARCH="amd64" ;;
    esac
    FNPACK_BIN="$CACHE_ROOT/fnpack-${FNPACK_VERSION}-linux-${FNPACK_HOST_ARCH}"
    if [ ! -x "$FNPACK_BIN" ]; then
        curl -fSL --retry 3 "https://static2.fnnas.com/fnpack/fnpack-${FNPACK_VERSION}-linux-${FNPACK_HOST_ARCH}" -o "$FNPACK_BIN.tmp"
        chmod +x "$FNPACK_BIN.tmp"
        mv -f "$FNPACK_BIN.tmp" "$FNPACK_BIN"
    fi
fi

echo "==> [4/5] 隔离目录打包 (platform=${PLATFORM}, version=${VERSION})..."
STAGE_DIR="$(mktemp -d)"
trap 'rm -rf -- "$STAGE_DIR"' EXIT
PKG_DIR="$STAGE_DIR/Magpie"
mkdir -p "$PKG_DIR/app/bin"
cp -a manifest ICON.PNG ICON_256.PNG app cmd config wizard "$PKG_DIR/"
cp "$BIN_FILE" "$PKG_DIR/app/bin/magpie"

python3 - "$PKG_DIR/manifest" "$PLATFORM" "$VERSION" <<'PY'
import pathlib, sys
path, platform, version = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
lines = []
for line in path.read_text(encoding="utf-8").splitlines(True):
    if "=" in line:
        key = line.split("=", 1)[0].strip()
        if key == "platform":
            line = f"platform              = {platform}\n"
        elif key == "version":
            line = f"version               = {version}\n"
    lines.append(line)
path.write_text("".join(lines), encoding="utf-8", newline="\n")
PY

for f in "$PKG_DIR"/cmd/* "$PKG_DIR/app/apply-config.sh" "$PKG_DIR/manifest" "$PKG_DIR"/wizard/* "$PKG_DIR"/config/* "$PKG_DIR/app/ui/config"; do
    [ -f "$f" ] && sed -i 's/\r$//' "$f"
done
chmod 755 "$PKG_DIR"/cmd/* "$PKG_DIR/app/apply-config.sh" "$PKG_DIR/app/bin/magpie"

if [ -n "$(find "$PKG_DIR" -type l -print -quit 2>/dev/null)" ]; then
    echo "打包失败：检测到符号链接" >&2
    exit 1
fi

OUT_FPK="$ROOT/dist/com.magpie.app-${OUT_SUFFIX}.fpk"
if [ -n "${FNPACK_KEY:-}" ] && [ -n "${FNPACK_CERT:-}" ]; then
    echo "使用开发者证书签名构建..."
    (cd "$STAGE_DIR" && "$FNPACK_BIN" build Magpie --key "$FNPACK_KEY" --cert "$FNPACK_CERT")
    RAW_FPK="$(ls -1 "$STAGE_DIR"/*.fpk | head -n 1)"
    python3 "$ROOT/scripts/normalize_fpk.py" --verify-only "$RAW_FPK"
    cp -f "$RAW_FPK" "$OUT_FPK"
else
    echo "未配置开发者证书，使用 --nosign 构建无签名包..."
    (cd "$STAGE_DIR" && "$FNPACK_BIN" build Magpie --nosign)
    RAW_FPK="$(ls -1 "$STAGE_DIR"/*.fpk | head -n 1)"
    python3 "$ROOT/scripts/normalize_fpk.py" "$RAW_FPK" "$OUT_FPK"
fi

echo "==> [5/5] 产物已就绪: $OUT_FPK ($(stat -c '%s' "$OUT_FPK") bytes)"
