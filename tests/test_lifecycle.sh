#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TEST_ROOT=$(mktemp -d)
APP_DEST="$TEST_ROOT/app"
PKG_VAR="$TEST_ROOT/var"
APPDATA_ROOT="$TEST_ROOT/appdata"
KEY='Lifecycle-Test-Key-0123456789._~-abcdefghijklmnopqrstuvwxyz'
cleanup() {
    if [[ -f "$PKG_VAR/magpie-web.pid" ]]; then
        bash "$ROOT/cmd/main" stop >/dev/null || true
    fi
    rm -rf -- "$TEST_ROOT"
}
trap cleanup EXIT

mkdir -p "$APP_DEST/bin" "$APP_DEST/ui" "$PKG_VAR/data" "$APPDATA_ROOT/com.hermes.agent/home"
cp "$ROOT/app/ui/config" "$APP_DEST/ui/config"
cp "$ROOT/app/apply-config.sh" "$APP_DEST/apply-config.sh"
printf 'model:\n  default: test\n' > "$APPDATA_ROOT/com.hermes.agent/home/config.yaml"

write_mock_magpie() {
    local dst="$1" ver="$2"
    cat > "$dst" <<SH
#!/usr/bin/env bash
set -eu
case "\${1:-}" in
    --version|version|-v)
        printf 'magpie %s\n' '$ver'
        ;;
    settings)
        [[ "\$2 \$3 \$4" == 'set noAutoUpdate off' ]]
        printf 'settings:%s:%s\n' "\$4" "\${MAGPIE_ADDR-unset}" >> "\$POLICY_LOG"
        mkdir -p "\$XDG_DATA_HOME"
        [[ -f "\$XDG_DATA_HOME/settings.json" ]] || printf '{}\n' > "\$XDG_DATA_HOME/settings.json"
        ;;
    lan)
        [[ "\$2" == on ]]
        printf 'lan:on:%s\n' "\${MAGPIE_ADDR-unset}" >> "\$POLICY_LOG"
        mkdir -p "\$XDG_DATA_HOME"
        printf '{"lan":true}\n' > "\$XDG_DATA_HOME/settings.json"
        ;;
    serve)
        printf 'ENV_HERMES=%s\nENV_ZED=%s\nENV_PATH=%s\nENV_ADDR=%s\nENV_VER=%s\n' \
            "\${HERMES_HOME-unset}" "\${MAGPIE_ZED_BIN-unset}" "\$PATH" "\${MAGPIE_ADDR-unset}" '$ver' > "\$ENV_DUMP"
        trap 'exit 0' TERM INT
        while true; do sleep 1; done
        ;;
    *) exit 2;;
esac
SH
    chmod 755 "$dst"
}

write_mock_magpie "$APP_DEST/bin/magpie" "0.1.7010"

export TRIM_APPDEST="$APP_DEST" TRIM_PKGVAR="$PKG_VAR" POLICY_LOG="$TEST_ROOT/policy.log" ENV_DUMP="$TEST_ROOT/env.dump"
export MAGPIE_FNOS_APPDATA_ROOTS="$APPDATA_ROOT"
export wizard_port=18431 wizard_web_key="$KEY" MAGPIE_ADDR=127.0.0.1:3425

# 1. Upgrade from older package with explicit lan=false: preserves lan=false,
#    migrates noAutoUpdate=off once, syncs runtime binary to $PKG_VAR/bin/magpie.
printf '{"lan":false}\n' > "$PKG_VAR/data/settings.json"
bash "$ROOT/cmd/upgrade_callback"
[[ -x "$PKG_VAR/bin/magpie" ]]
[[ $("$PKG_VAR/bin/magpie" --version) == "magpie 0.1.7010" ]]
[[ $(grep -c '^settings:off:unset$' "$POLICY_LOG") -eq 1 ]]
[[ $(grep -c '^lan:on:unset$' "$POLICY_LOG" || true) -eq 0 ]]
grep -Fxq "MAGPIE_WEB_PORT=18431" "$PKG_VAR/magpie.env"
grep -Fxq "MAGPIE_WEB_KEY=$KEY" "$PKG_VAR/magpie.env"
grep -Fq '"port": "18431"' "$APP_DEST/ui/config"
grep -Fq '"url": "/"' "$APP_DEST/ui/config"
! grep -q 'wizard_web_key' "$APP_DEST/ui/config"

# 2. Subsequent upgrade with empty wizard inputs MUST preserve custom port & key
#    and MUST NOT re-flip noAutoUpdate.
export wizard_port="" wizard_web_key=""
bash "$ROOT/cmd/upgrade_callback"
[[ $(grep -c '^settings:off:unset$' "$POLICY_LOG") -eq 1 ]]
grep -Fxq "MAGPIE_WEB_PORT=18431" "$PKG_VAR/magpie.env"
grep -Fxq "MAGPIE_WEB_KEY=$KEY" "$PKG_VAR/magpie.env"
grep -Fq '"port": "18431"' "$APP_DEST/ui/config"

# 3. Simulate online self-update to newer version (0.1.7099) in writable runtime bin.
#    Restart / FPK sync with older packaged 0.1.7010 MUST NOT downgrade runtime bin.
write_mock_magpie "$PKG_VAR/bin/magpie" "0.1.7099"
bash "$ROOT/cmd/upgrade_callback"
[[ $("$PKG_VAR/bin/magpie" --version) == "magpie 0.1.7099" ]]

# 4. Future FPK upgrade with newer packaged version (0.1.8000) DOES upgrade runtime bin.
write_mock_magpie "$APP_DEST/bin/magpie" "0.1.8000"
bash "$ROOT/cmd/upgrade_callback"
[[ $("$PKG_VAR/bin/magpie" --version) == "magpie 0.1.8000" ]]

[[ $("$PKG_VAR/bin/magpie.previous" --version) == 'magpie 0.1.7099' ]]

# Preserve an unrecognized release suffix and a failed probe instead of downgrading.
write_mock_magpie "$PKG_VAR/bin/magpie" '0.1.9000-stable'
bash "$ROOT/cmd/upgrade_callback"
[[ $("$PKG_VAR/bin/magpie" --version) == 'magpie 0.1.9000-stable' ]]
printf '#!/bin/sh\nprintf "magpie 0.1.1000\\n"\nexit 1\n' > "$PKG_VAR/bin/magpie"
cp "$PKG_VAR/bin/magpie" "$TEST_ROOT/before"
bash "$ROOT/cmd/upgrade_callback"
cmp "$TEST_ROOT/before" "$PKG_VAR/bin/magpie"
write_mock_magpie "$PKG_VAR/bin/magpie" '0.1.9000'

# Legacy installation has no saved port; replace the UI between callbacks.
sed -i '/^MAGPIE_WEB_PORT=/d' "$PKG_VAR/magpie.env"
bash "$ROOT/cmd/upgrade_init"
cp "$ROOT/app/ui/config" "$APP_DEST/ui/config"
bash "$ROOT/cmd/upgrade_callback"
grep -Fxq 'MAGPIE_WEB_PORT=18431' "$PKG_VAR/magpie.env"
[[ ! -e "$PKG_VAR/.upgrade-port" ]]

# 5. Fresh install enables LAN and online updates, syncs binary, saves key/port.
rm -rf "$PKG_VAR/bin" "$PKG_VAR/data/settings.json" "$PKG_VAR/fnos-package-policy-v1" "$PKG_VAR/fnos-online-update-v1"
export wizard_port=18432 wizard_web_key='Fresh-Install-Key-0123456789._~-abcdefgh'
bash "$ROOT/cmd/install_callback"
grep -Fxq 'MAGPIE_WEB_PORT=18432' "$PKG_VAR/magpie.env"
grep -Fxq 'MAGPIE_WEB_KEY=Fresh-Install-Key-0123456789._~-abcdefgh' "$PKG_VAR/magpie.env"
grep -Fq '"lan":true' "$PKG_VAR/data/settings.json"
grep -Fq '"port": "18432"' "$APP_DEST/ui/config"
grep -Fq '"url": "/"' "$APP_DEST/ui/config"
! grep -q 'wizard_web_key' "$APP_DEST/ui/config"

# 6. Config callback: empty fields preserve existing values; partial updates work.
export wizard_port="" wizard_web_key=""
bash "$ROOT/cmd/config_callback"
grep -Fxq 'MAGPIE_WEB_PORT=18432' "$PKG_VAR/magpie.env"
grep -Fxq 'MAGPIE_WEB_KEY=Fresh-Install-Key-0123456789._~-abcdefgh' "$PKG_VAR/magpie.env"
export wizard_port="18433" wizard_web_key=""
bash "$ROOT/cmd/config_callback"
grep -Fxq 'MAGPIE_WEB_PORT=18433' "$PKG_VAR/magpie.env"
grep -Fxq 'MAGPIE_WEB_KEY=Fresh-Install-Key-0123456789._~-abcdefgh' "$PKG_VAR/magpie.env"
grep -Fq '"port": "18433"' "$APP_DEST/ui/config"

# 7. Validation rejects invalid ports and keys.
printf '{"lan":true,"port":19451}\n' > "$PKG_VAR/data/settings.json"
for callback in install upgrade config; do
    for port in 3425 19451; do
        if wizard_port="$port" wizard_web_key="$KEY" bash "$ROOT/cmd/${callback}_callback" 2>/dev/null; then
            echo "unexpected Web/gateway conflict accepted by $callback" >&2
            exit 1
        fi
    done
    grep -Fxq 'MAGPIE_WEB_PORT=18433' "$PKG_VAR/magpie.env"
done
for bad_port in 0 80 1023 65536 abc; do
    if wizard_port="$bad_port" wizard_web_key="" bash "$ROOT/cmd/config_callback" 2>/dev/null; then
        echo "expected invalid port rejection: $bad_port" >&2
        exit 1
    fi
done
for bad_key in short "has space 1234567890" "bad/slash/1234567890"; do
    if wizard_port="" wizard_web_key="$bad_key" bash "$ROOT/cmd/config_callback" 2>/dev/null; then
        echo "expected invalid key rejection: $bad_key" >&2
        exit 1
    fi
done

# 8. Unit tests for Hermes detection & Zed exclusion helpers.
# shellcheck source=cmd/common
. "$ROOT/cmd/common"
unset HERMES_HOME MAGPIE_ZED_BIN
[[ "$(magpie_detect_hermes_home)" == "$APPDATA_ROOT/com.hermes.agent/home" ]]
rm -rf "$APPDATA_ROOT/com.hermes.agent/home"
mkdir -p "$APPDATA_ROOT/com.hermes.agent/userhome/.hermes"
printf 'model:\n  default: test\n' > "$APPDATA_ROOT/com.hermes.agent/userhome/.hermes/config.yaml"
[[ "$(magpie_detect_hermes_home)" == "$APPDATA_ROOT/com.hermes.agent/userhome/.hermes" ]]
ZED_RESOLVED=$(magpie_resolve_zed_bin)
[[ "$ZED_RESOLVED" != "/usr/sbin/zed" && "$ZED_RESOLVED" != "/sbin/zed" ]]

# 9. On Linux with /proc, test full start/status/stop, 0600 log file, and runtime env vars!
if [[ -r /proc/self/environ ]]; then
    write_mock_magpie "$PKG_VAR/bin/magpie" "0.1.8050"
    # Fail the second atomic rename after launch. No service or logger may survive.
    mv() {
        if [[ ${!#} == "$TRIM_PKGVAR/magpie-web.pid" ]]; then
            cp "${@: -2:1}" "$TRIM_PKGVAR/failed-state"
            return 1
        fi
        command mv "$@"
    }
    export -f mv
    if bash "$ROOT/cmd/main" start 2>"$TEST_ROOT/failure.log"; then exit 1; fi
    unset -f mv
    mapfile -t failed < "$PKG_VAR/failed-state"
    for child in "${failed[0]}" "${failed[1]}"; do
        if kill -0 "$child" 2>/dev/null; then echo 'orphaned process' >&2; exit 1; fi
    done
    [[ ! -e "$PKG_VAR/magpie.pid" && ! -e "$PKG_VAR/magpie-web.pid" ]]

    # Both starts must succeed, but only one may launch a service.
    bash "$ROOT/cmd/main" start > "$TEST_ROOT/start1" & first=$!
    bash "$ROOT/cmd/main" start > "$TEST_ROOT/start2" & second=$!
    wait "$first"; wait "$second"
    [[ $(grep -h -c '启动成功' "$TEST_ROOT/start1" "$TEST_ROOT/start2" | tr -d '\n') =~ ^(10|01)$ ]]
    [[ "$(bash "$ROOT/cmd/main" status)" == "running" ]]
    [[ "$(stat -c '%a' "$PKG_VAR/magpie.log")" == "600" ]]
    grep -Fxq "ENV_HERMES=$APPDATA_ROOT/com.hermes.agent/userhome/.hermes" "$ENV_DUMP"
    grep -Fxq "ENV_ZED=$ZED_RESOLVED" "$ENV_DUMP"
    grep -Fxq "ENV_PATH=$PKG_VAR/shims:/usr/local/bin:/usr/bin:/bin" "$ENV_DUMP"
    grep -Fxq "ENV_ADDR=unset" "$ENV_DUMP"
    grep -Fxq "ENV_VER=0.1.8050" "$ENV_DUMP"
    bash "$ROOT/cmd/main" stop
    if bash "$ROOT/cmd/main" status >/dev/null 2>&1; then
        echo "expected stopped status after stop" >&2
        exit 1
    fi
    # Verify real fnOS Hermes CLI path takes precedence over shim when present.
    mkdir -p "$APPDATA_ROOT/com.hermes.agent/hermes-agent/.hermes/bin"
    printf '#!/bin/sh\necho hermes 1.0.6\n' > "$APPDATA_ROOT/com.hermes.agent/hermes-agent/.hermes/bin/hermes"
    chmod 755 "$APPDATA_ROOT/com.hermes.agent/hermes-agent/.hermes/bin/hermes"
    bash "$ROOT/cmd/main" start
    grep -Fxq "ENV_PATH=$APPDATA_ROOT/com.hermes.agent/hermes-agent/.hermes/bin:/usr/local/bin:/usr/bin:/bin" "$ENV_DUMP"
    [[ ! -e "$PKG_VAR/shims/hermes" ]]
    bash "$ROOT/cmd/main" stop
fi

# Run a stream through the real logger without restarting between lines.
truncate -s 5242879 "$PKG_VAR/magpie.log"
printf '%s\n' 'GET /?k=private-one&foo=1&k=private-two HTTP/1.1' 'next line' | bash "$ROOT/cmd/main" log-stream
[[ $(stat -c %s "$PKG_VAR/magpie.log.1") == 5242879 ]]
[[ $(stat -c %a "$PKG_VAR/magpie.log") == 600 ]]
grep -Fxq 'GET /?k=[REDACTED]&foo=1&k=[REDACTED] HTTP/1.1' "$PKG_VAR/magpie.log"
grep -Fxq 'next line' "$PKG_VAR/magpie.log"

echo 'fnOS lifecycle, migration, rollback, locking, log rotation and integration tests passed'
