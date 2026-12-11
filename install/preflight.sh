#!/usr/bin/env bash
#
# ARGUS - Installation Preflight Check
# Version: 1.0.0
#
# Read-only system and repository validation.
# This script does not install packages, modify configuration,
# start services or change network settings.

set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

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

check_command() {
    if command -v "$1" >/dev/null 2>&1; then
        pass "$1: $(command -v "$1")"
    else
        warn "$1 is not installed"
    fi
}

check_file() {
    if [[ -f "$REPO_DIR/$1" ]]; then
        pass "$1"
    else
        fail "Missing repository file: $1"
    fi
}

check_external_path() {
    if [[ -e "$1" ]]; then
        pass "$1 exists"
    else
        warn "$1 is not available"
    fi
}

check_config() {
    local file="$1"
    local mode

    if [[ ! -f "$file" ]]; then
        warn "$file has not been configured"
        return
    fi

    pass "$file exists"

    if mode="$(stat -c '%a' "$file" 2>/dev/null)"; then
        case "$mode" in
            600|400)
                pass "$file permissions: $mode"
                ;;
            *)
                warn "$file permissions: $mode (600 recommended)"
                ;;
        esac
    else
        warn "Unable to inspect permissions: $file"
    fi
}

check_python_module() {
    if ! command -v python3 >/dev/null 2>&1; then
        warn "Cannot check Python module: $1"
        return
    fi

    if python3 -c \
        'import importlib, sys; importlib.import_module(sys.argv[1])' \
        "$1" >/dev/null 2>&1; then
        pass "Python module: $1"
    else
        warn "Python module unavailable: $1"
    fi
}

printf '\n'
printf 'ARGUS Installation Preflight Check\n'
printf '==================================\n'
printf 'Repository: %s\n' "$REPO_DIR"
printf 'Hostname:   %s\n' "$(hostname)"
printf 'Date:       %s\n' "$(date -Is)"

# ============================================================
# Operating system
# ============================================================

section "Operating System"

if [[ "$(uname -s)" == "Linux" ]]; then
    pass "Linux operating system"
else
    fail "Linux is required"
fi

ARCH="$(uname -m)"

case "$ARCH" in
    aarch64|armv7l)
        pass "ARM architecture: $ARCH"
        ;;
    *)
        warn "Architecture: $ARCH (not the reference platform)"
        ;;
esac

if [[ -r /etc/os-release ]]; then
    grep -E '^(PRETTY_NAME|ID|VERSION_ID)=' /etc/os-release
else
    warn "Operating system identification unavailable"
fi

printf 'Kernel: %s\n' "$(uname -r)"

if [[ -r /proc/device-tree/model ]]; then
    MODEL="$(tr -d '\000' < /proc/device-tree/model)"
    printf 'Hardware: %s\n' "$MODEL"

    if [[ "$MODEL" == *"Raspberry Pi"* ]]; then
        pass "Raspberry Pi detected"
    else
        warn "Hardware differs from the reference platform"
    fi
else
    warn "Device tree model unavailable"
fi

# ============================================================
# Permissions
# ============================================================

section "Permissions"

if [[ "$EUID" -eq 0 ]]; then
    pass "Running with root privileges"
else
    warn "Root privileges will be required for installation"
fi

# ============================================================
# Repository files
# ============================================================

section "Repository Files"

REQUIRED_FILES=(
    "README.md"
    "CHANGELOG.md"
    "docs/INSTALLATION.md"
    "docs/SECURITY.md"
    "docs/MQTT-TOPICS.md"
    "install/packages-apt.txt"
    "install/requirements.txt"
    "mqtt/mqtt.env.example"
    "connectivity/wifi/wifi_rssi_mqtt.py"
    "connectivity/wifi/wifi_rssi_mqtt.service"
    "connectivity/wifi/wifi.env.example"
    "connectivity/vodafone/vdf-login.py"
    "connectivity/vodafone/vdf-login.service"
    "connectivity/vodafone/vdf-login.timer"
    "connectivity/vodafone/vdf-login.env.example"
    "connectivity/cloudflare/cloudflared.service"
    "connectivity/cloudflare/cloudflared-mqtt.service"
    "connectivity/cloudflare/cloudflared-mqtts.service"
    "connectivity/cloudflare/config.yml.example"
    "power-management/wittypi/wittyPi_mqtt.py"
    "power-management/wittypi/wittyPi.sh"
    "power-management/wittypi/wittypi-mqtt.service"
    "zigbee/zigbee2mqtt.service"
    "zigbee/configuration.yaml.example"
)

for file in "${REQUIRED_FILES[@]}"; do
    check_file "$file"
done

# ============================================================
# System commands
# ============================================================

section "System Commands"

for cmd in \
    python3 \
    systemctl \
    apt-get \
    dpkg-query \
    nmcli \
    ip \
    ss \
    curl \
    git \
    ssh \
    sudo \
    uptime \
    iw
do
    check_command "$cmd"
done

# ============================================================
# Debian package status
# ============================================================

section "APT Packages"

if command -v dpkg-query >/dev/null 2>&1 &&
   [[ -r "$SCRIPT_DIR/packages-apt.txt" ]]; then

    while IFS= read -r package || [[ -n "$package" ]]; do
        package="${package%%#*}"
        package="${package//[[:space:]]/}"

        [[ -z "$package" ]] && continue

        status="$(dpkg-query -W \
            -f='${Status}' "$package" 2>/dev/null || true)"

        if [[ "$status" == "install ok installed" ]]; then
            pass "Package installed: $package"
        else
            warn "Package not installed: $package"
        fi
    done < "$SCRIPT_DIR/packages-apt.txt"
else
    warn "APT package status cannot be checked"
fi

# ============================================================
# Python environment
# ============================================================

section "Python Environment"

if command -v python3 >/dev/null 2>&1; then
    pass "$(python3 --version 2>&1)"

    check_python_module "paho.mqtt.client"
    check_python_module "gpiozero"
    check_python_module "lgpio"
else
    warn "Python 3 is not installed"
fi

# ============================================================
# Python source syntax
# ============================================================

section "Python Source Syntax"

if command -v python3 >/dev/null 2>&1; then
    PYTHON_FILES=(
        "connectivity/wifi/wifi_rssi_mqtt.py"
        "connectivity/vodafone/vdf-login.py"
        "power-management/wittypi/wittyPi_mqtt.py"
    )

    for file in "${PYTHON_FILES[@]}"; do
        if [[ ! -f "$REPO_DIR/$file" ]]; then
            continue
        fi

        if python3 -c '
import ast
import sys
import tokenize

with tokenize.open(sys.argv[1]) as source:
    ast.parse(source.read(), filename=sys.argv[1])
' "$REPO_DIR/$file"; then
            pass "Python syntax: $file"
        else
            fail "Python syntax error: $file"
        fi
    done
else
    warn "Python syntax checks skipped"
fi

# ============================================================
# Shell source syntax
# ============================================================

section "Shell Source Syntax"

while IFS= read -r -d '' file; do
    relative="${file#"$REPO_DIR/"}"

    if bash -n "$file"; then
        pass "Shell syntax: $relative"
    else
        fail "Shell syntax error: $relative"
    fi
done < <(
    find "$REPO_DIR" \
        -path "$REPO_DIR/.git" -prune -o \
        -type f -name '*.sh' -print0
)

# ============================================================
# External components
# ============================================================

section "Cloudflare"

check_command cloudflared
check_external_path /usr/bin/cloudflared
check_external_path /usr/local/bin/cloudflared
check_config /etc/cloudflared/config.yml

section "Witty Pi"

check_external_path /opt/wittypi
check_external_path /etc/init.d/wittypi
check_external_path /opt/uwi

section "Zigbee2MQTT"

check_command node
check_command npm
check_external_path /opt/zigbee2mqtt
check_config /opt/zigbee2mqtt/data/configuration.yaml

if [[ -d /dev/serial/by-id ]]; then
    printf 'Serial devices:\n'
    ls -l /dev/serial/by-id/
else
    warn "No persistent USB serial device directory found"
fi

# ============================================================
# Configuration files
# ============================================================

section "Configuration Files"

check_config /etc/mqtt.env
check_config /etc/wifi.env
check_config /etc/vdf-login.env

# ============================================================
# Network interfaces
# ============================================================

section "Network Interfaces"

if command -v ip >/dev/null 2>&1; then
    ip -brief link

    for interface in wlan0 eth0; do
        if ip link show "$interface" >/dev/null 2>&1; then
            pass "Network interface: $interface"
        else
            warn "Reference interface unavailable: $interface"
        fi
    done
else
    warn "Network interface checks skipped"
fi

# ============================================================
# Disk space
# ============================================================

section "Disk Space"

df -h "$REPO_DIR" /

# ============================================================
# Summary
# ============================================================

section "Preflight Summary"

printf 'Passed:   %d\n' "$PASS_COUNT"
printf 'Warnings: %d\n' "$WARN_COUNT"
printf 'Failed:   %d\n' "$FAIL_COUNT"

if (( FAIL_COUNT > 0 )); then
    printf '\nPreflight failed. Review the errors above.\n'
    exit 1
fi

if (( WARN_COUNT > 0 )); then
    printf '\nPreflight completed with warnings.\n'
    printf 'Review all warnings before installation.\n'
else
    printf '\nPreflight completed successfully.\n'
fi

printf 'No system changes were performed.\n'

exit 0
