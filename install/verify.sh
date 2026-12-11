#!/usr/bin/env bash
#
# ARGUS - Installation Verification
# Version: 1.0.0
#
# Read-only verification of installed components.
# No service activation, MQTT commands or hardware operations.

set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

COMPONENT="all"

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

usage() {
    cat <<'HELP'
ARGUS Installation Verification

Usage:
    verify.sh [OPTIONS]

Options:
    --help              Show this help
    --all               Verify all components (default)
    --component NAME    Verify one component

Components:
    wifi
    vodafone
    wittypi
    cloudflare
    zigbee
    all

Exit codes:
    0   No verification failures
    1   Verification failures detected
    2   Invalid arguments

This script performs read-only checks.
HELP
}

pass() {
    printf '[PASS] %s\n' "$*"
    PASS_COUNT=$((PASS_COUNT + 1))
}

warn() {
    printf '[WARN] %s\n' "$*"
    WARN_COUNT=$((WARN_COUNT + 1))
}

fail() {
    printf '[FAIL] %s\n' "$*"
    FAIL_COUNT=$((FAIL_COUNT + 1))
}

section() {
    printf '\n===== %s =====\n' "$*"
}

while (( $# > 0 )); do
    case "$1" in
        --help|-h)
            usage
            exit 0
            ;;
        --all)
            COMPONENT="all"
            ;;
        --component)
            if [[ $# -lt 2 ]]; then
                printf 'Missing component name\n' >&2
                exit 2
            fi
            COMPONENT="$2"
            shift
            ;;
        *)
            printf 'Unknown option: %s\n' "$1" >&2
            exit 2
            ;;
    esac
    shift
done

case "$COMPONENT" in
    all|wifi|vodafone|wittypi|cloudflare|zigbee)
        ;;
    *)
        printf 'Unknown component: %s\n' "$COMPONENT" >&2
        exit 2
        ;;
esac

selected() {
    [[ "$COMPONENT" == "all" || "$COMPONENT" == "$1" ]]
}

# ============================================================
# Installed files
# ============================================================

check_file() {
    if [[ -f "$1" ]]; then
        pass "File exists: $1"
    else
        fail "Missing file: $1"
    fi
}

check_directory() {
    if [[ -d "$1" ]]; then
        pass "Directory exists: $1"
    else
        fail "Missing directory: $1"
    fi
}

check_executable() {
    if [[ -f "$1" && -x "$1" ]]; then
        pass "Executable: $1"
    else
        fail "Missing or non-executable file: $1"
    fi
}

compare_file() {
    local relative="$1"
    local destination="$2"

    if [[ ! -f "$REPO_DIR/$relative" ]]; then
        fail "Missing repository source: $relative"
        return
    fi

    if [[ ! -f "$destination" ]]; then
        fail "Not installed: $destination"
        return
    fi

    if cmp -s "$REPO_DIR/$relative" "$destination"; then
        pass "Matches repository: $destination"
    else
        warn "Differs from repository: $destination"
    fi
}

# ============================================================
# Configuration files
# ============================================================

check_config() {
    local file="$1"
    local mode

    if [[ ! -f "$file" ]]; then
        fail "Missing configuration: $file"
        return
    fi

    pass "Configuration exists: $file"

    mode="$(stat -c '%a' "$file" 2>/dev/null || true)"

    case "$mode" in
        600|400)
            pass "Configuration permissions: $mode"
            ;;
        *)
            warn "Review permissions: $file ($mode)"
            ;;
    esac
}

check_env_key() {
    local file="$1"
    local key="$2"

    [[ -f "$file" ]] || return

    if grep -qE "^[[:space:]]*${key}=.+" "$file"; then
        pass "Configuration key present: $key"
    else
        fail "Missing or empty key: $key in $file"
    fi
}

# ============================================================
# Systemd services
# ============================================================

check_service() {
    local unit="$1"
    local expected="${2:-running}"
    local load_state
    local active_state
    local enabled_state
    local result

    if ! command -v systemctl >/dev/null 2>&1; then
        fail "systemctl unavailable"
        return
    fi

    load_state="$(systemctl show \
        -p LoadState --value "$unit" 2>/dev/null || true)"

    if [[ "$load_state" != "loaded" ]]; then
        fail "Unit not loaded: $unit"
        return
    fi

    pass "Unit loaded: $unit"

    active_state="$(systemctl is-active "$unit" 2>/dev/null || true)"
    enabled_state="$(systemctl is-enabled "$unit" 2>/dev/null || true)"
    result="$(systemctl show \
        -p Result --value "$unit" 2>/dev/null || true)"

    printf '       Active:  %s\n' "$active_state"
    printf '       Enabled: %s\n' "$enabled_state"
    printf '       Result:  %s\n' "$result"

    case "$active_state" in
        active)
            pass "Unit active: $unit"
            ;;
        failed)
            fail "Unit failed: $unit"
            ;;
        inactive)
            if [[ "$expected" == "oneshot" &&
                  "$result" == "success" ]]; then
                pass "Oneshot inactive without reported failure: $unit"
            else
                warn "Unit inactive: $unit"
            fi
            ;;
        *)
            warn "Unit state: $unit ($active_state)"
            ;;
    esac

    case "$enabled_state" in
        enabled|enabled-runtime)
            pass "Unit enabled: $unit"
            ;;
        *)
            warn "Unit enablement: $unit ($enabled_state)"
            ;;
    esac
}

# ============================================================
# Local TCP listeners
# ============================================================

check_port() {
    local port="$1"
    local description="$2"

    if ! command -v ss >/dev/null 2>&1; then
        warn "Cannot inspect TCP port $port"
        return
    fi

    if ss -H -ltn "sport = :$port" | grep -q .; then
        pass "TCP listener $port: $description"
    else
        warn "No TCP listener on $port: $description"
    fi
}

# ============================================================
# Shared MQTT configuration
# ============================================================

verify_mqtt() {
    section "Shared MQTT Configuration"

    check_config /etc/mqtt.env

    check_env_key /etc/mqtt.env MQTT_USERNAME
    check_env_key /etc/mqtt.env MQTT_PASSWORD

    if [[ -f /etc/mqtt.env ]]; then
        if grep -qE '^[[:space:]]*MQTT_BROKER=.+' /etc/mqtt.env; then
            pass "Optional configuration key present: MQTT_BROKER"
        else
            pass "MQTT_BROKER: Python default 127.0.0.1"
        fi

        if grep -qE '^[[:space:]]*MQTT_PORT=.+' /etc/mqtt.env; then
            pass "Optional configuration key present: MQTT_PORT"
        else
            pass "MQTT_PORT: Python default 18830"
        fi
    fi
}

# ============================================================
# Wi-Fi telemetry
# ============================================================

verify_wifi() {
    section "Wi-Fi Telemetry"

    check_executable /usr/local/bin/wifi_rssi_mqtt.py

    compare_file \
        connectivity/wifi/wifi_rssi_mqtt.py \
        /usr/local/bin/wifi_rssi_mqtt.py

    check_config /etc/wifi.env

    check_env_key /etc/wifi.env WIFI_TARGET_SSIDS
    check_env_key /etc/wifi.env WIFI_NETWORKS

    check_service wifi_rssi_mqtt.service
}

# ============================================================
# Vodafone hotspot login
# ============================================================

verify_vodafone() {
    section "Vodafone Hotspot Login"

    check_executable /usr/local/bin/vdf-login.py

    compare_file \
        connectivity/vodafone/vdf-login.py \
        /usr/local/bin/vdf-login.py

    check_config /etc/vdf-login.env

    check_env_key /etc/vdf-login.env VDF_USER
    check_env_key /etc/vdf-login.env VDF_PASS

    check_service vdf-login.service oneshot

    printf '\nOptional Vodafone timer:\n'

    if command -v systemctl >/dev/null 2>&1; then
        systemctl show vdf-login.timer \
            -p LoadState \
            -p ActiveState \
            -p UnitFileState \
            2>/dev/null || true
    fi

    printf 'The Vodafone timer is optional.\n'
}

# ============================================================
# Witty Pi power management
# ============================================================

verify_wittypi() {
    section "Witty Pi Power Management"

    check_directory /opt/wittypi
    check_directory /opt/uwi

    check_executable /usr/local/bin/wittyPi_mqtt.py
    check_executable /usr/local/bin/wittyPi.sh

    compare_file \
        power-management/wittypi/wittyPi_mqtt.py \
        /usr/local/bin/wittyPi_mqtt.py

    compare_file \
        power-management/wittypi/wittyPi.sh \
        /usr/local/bin/wittyPi.sh

    check_service wittypi.service
    check_service wittypi-mqtt.service
    check_service uwi.service

    check_port 8000 "UUGear Web Interface"

    warn "GPIO, RTC, battery and alarm behavior require manual validation."
}

# ============================================================
# Cloudflare connectivity
# ============================================================

verify_cloudflare() {
    section "Cloudflare Connectivity"

    check_executable /usr/bin/cloudflared
    check_executable /usr/local/bin/cloudflared

    check_config /etc/cloudflared/config.yml

    check_service cloudflared.service
    check_service cloudflared-mqtt.service
    check_service cloudflared-mqtts.service

    check_port 18830 "MQTT TLS proxy"
    check_port 18831 "MQTT TCP proxy"
    check_port 20241 "Cloudflare metrics endpoint"

    if command -v curl >/dev/null 2>&1; then
        if curl \
            --noproxy '*' \
            --fail \
            --silent \
            --max-time 5 \
            --output /dev/null \
            http://127.0.0.1:20241/ready
        then
            pass "Cloudflare readiness endpoint"
        else
            warn "Cloudflare readiness endpoint unavailable"
        fi
    else
        warn "curl unavailable; readiness check skipped"
    fi
}

# ============================================================
# Zigbee2MQTT
# ============================================================

verify_zigbee() {
    section "Zigbee2MQTT Integration"

    check_directory /opt/zigbee2mqtt
    check_config /opt/zigbee2mqtt/data/configuration.yaml

    for command in node npm; do
        if command -v "$command" >/dev/null 2>&1; then
            pass "$command available"
        else
            fail "$command unavailable"
        fi
    done

    check_service zigbee2mqtt.service

    check_port 8080 "Zigbee2MQTT frontend"

    if [[ -d /dev/serial/by-id ]]; then
        pass "Persistent USB serial device directory exists"
    else
        warn "No persistent USB serial device directory"
    fi

    warn "Zigbee coordinator and MQTT communication require manual validation."
}

# ============================================================
# Main
# ============================================================

printf '\n'
printf 'ARGUS Installation Verification\n'
printf '===============================\n'
printf 'Repository: %s\n' "$REPO_DIR"
printf 'Hostname:   %s\n' "$(hostname)"
printf 'Component:  %s\n' "$COMPONENT"
printf 'Date:       %s\n' "$(date -Is)"

if selected wifi || selected wittypi || selected zigbee; then
    verify_mqtt
fi

if selected wifi; then
    verify_wifi
fi

if selected vodafone; then
    verify_vodafone
fi

if selected wittypi; then
    verify_wittypi
fi

if selected cloudflare; then
    verify_cloudflare
fi

if selected zigbee; then
    verify_zigbee
fi

# ============================================================
# Summary
# ============================================================

section "Verification Summary"

printf 'Component: %s\n' "$COMPONENT"
printf 'Passed:    %d\n' "$PASS_COUNT"
printf 'Warnings:  %d\n' "$WARN_COUNT"
printf 'Failed:    %d\n' "$FAIL_COUNT"

printf '\nNo system changes were performed.\n'

if (( FAIL_COUNT > 0 )); then
    printf 'Verification failed. Review missing components.\n'
    exit 1
fi

if (( WARN_COUNT > 0 )); then
    printf 'Verification completed with warnings.\n'
else
    printf 'Verification completed successfully.\n'
fi

exit 0
