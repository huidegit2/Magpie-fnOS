#!/bin/bash
# Prepare private runtime files for the fnOS package account. The Sign in key
# itself is written by the install/config/upgrade callbacks into magpie.env.
set -euo pipefail
VAR_DIR="${TRIM_PKGVAR:?TRIM_PKGVAR is required}"
APP_DIR="${TRIM_APPDEST:?TRIM_APPDEST is required}"
RUN_USER="${TRIM_USERNAME:-Magpie}"
RUN_GROUP="${TRIM_GROUPNAME:-$RUN_USER}"
ENV_FILE="$VAR_DIR/magpie.env"

if [[ ! -s "$ENV_FILE" ]]; then
    echo "缺少 Magpie Web 配置文件: $ENV_FILE" >&2
    exit 1
fi
if [[ ! -f "$APP_DIR/ui/config" ]]; then
    echo "缺少 Magpie 桌面入口配置: $APP_DIR/ui/config" >&2
    exit 1
fi

mkdir -p "$VAR_DIR/bin" "$VAR_DIR/home" "$VAR_DIR/config" "$VAR_DIR/data" \
    "$VAR_DIR/cache" "$VAR_DIR/state" "$VAR_DIR/tmp"
chmod 700 "$VAR_DIR" "$VAR_DIR/bin" "$VAR_DIR/home" "$VAR_DIR/config" \
    "$VAR_DIR/data" "$VAR_DIR/cache" "$VAR_DIR/state" "$VAR_DIR/tmp"
chmod 600 "$ENV_FILE"

if [[ "$(id -u)" == 0 ]]; then
    if ! id -u "$RUN_USER" >/dev/null 2>&1; then
        echo "飞牛应用运行用户不存在: $RUN_USER" >&2
        exit 1
    fi
    chown "$RUN_USER:$RUN_GROUP" "$VAR_DIR" "$ENV_FILE" \
        "$VAR_DIR/bin" "$VAR_DIR/home" "$VAR_DIR/config" "$VAR_DIR/data" \
        "$VAR_DIR/cache" "$VAR_DIR/state" "$VAR_DIR/tmp"
    if [[ -d "$VAR_DIR/shims" ]]; then
        chown -R "$RUN_USER:$RUN_GROUP" "$VAR_DIR/shims"
    fi
fi
