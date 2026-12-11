#!/usr/bin/env bash
#
# ARGUS - Central Installation Script
# Version: 1.0.0
#
# Default mode: dry-run
# No automatic service activation.
# No automatic network configuration.
# Existing configuration files are preserved.

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

APPLY=false
COMPONENT="all"
BACKUP_DIR="/var/backups/argus/$(date +%Y%m%d-%H%M%S)-$$"

INSTALLED=0
UNCHANGED=0
PRESERVED=0
PLANNED=0

usage() {
    cat <<'HELP'
ARGUS Central Installer

Usage:
    install.sh [OPTIONS]

Options:
    --help              Show this help
    --dry-run           Simulate installation (default)
    --apply             Apply installation
    --all               Select all components
    --component NAME    Select one component

Components:
    wifi
    vodafone
    wittypi
    cloudflare
    zigbee
    all

Examples:
    ./install/install.sh
    ./install/install.sh --dry-run
    ./install/install.sh --component wifi
    sudo ./install/install.sh --apply --component wifi
    sudo ./install/install.sh --apply --all

The installer does not install third-party software,
activate services or modify network settings.
HELP
}

log() {
    printf '[INFO] %s\n' "$*"
}

warn() {
    printf '[WARN] %s\n' "$*"
}

die() {
    printf '[ERROR] %s\n' "$*" >&2
    exit 1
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
        --dry-run)
            APPLY=false
            ;;
        --apply)
            APPLY=true
            ;;
        --all)
            COMPONENT="all"
            ;;
        --component)
            [[ $# -ge 2 ]] || die "Missing component name"
            COMPONENT="$2"
            shift
            ;;
        *)
            die "Unknown option: $1"
            ;;
    esac
    shift
done

case "$COMPONENT" in
    all|wifi|vodafone|wittypi|cloudflare|zigbee)
        ;;
    *)
        die "Unknown component: $COMPONENT"
        ;;
esac

if [[ "$APPLY" == true && "$EUID" -ne 0 ]]; then
    die "Root privileges are required for --apply"
fi

selected() {
    [[ "$COMPONENT" == "all" || "$COMPONENT" == "$1" ]]
}

# ============================================================
# File installation
# ============================================================

deploy_file() {
    local relative="$1"
    local destination="$2"
    local mode="$3"
    local policy="${4:-replace}"
    local source="$REPO_DIR/$relative"
    local backup

    [[ -f "$source" ]] || die "Missing source: $relative"

    if [[ -L "$destination" ]]; then
        die "Refusing to overwrite symbolic link: $destination"
    fi

    if [[ -e "$destination" && ! -f "$destination" ]]; then
        die "Destination is not a regular file: $destination"
    fi

    if [[ -f "$destination" ]]; then

        if [[ "$policy" == "preserve" ]]; then
            printf '[KEEP] %s\n' "$destination"
            PRESERVED=$((PRESERVED + 1))
            return
        fi

        if cmp -s "$source" "$destination"; then
            printf '[SAME] %s\n' "$destination"
            UNCHANGED=$((UNCHANGED + 1))
            return
        fi

        backup="$BACKUP_DIR$destination"

        if [[ "$APPLY" == true ]]; then
            install -d -m 700 "$(dirname "$backup")"
            cp -a -- "$destination" "$backup"
            printf '[BACKUP] %s\n' "$backup"
        else
            printf '[PLAN] Backup %s\n' "$destination"
        fi
    fi

    if [[ "$APPLY" == true ]]; then
        mkdir -p -- "$(dirname "$destination")"

        install \
            -o root \
            -g root \
            -m "$mode" \
            -- "$source" "$destination"

        printf '[INSTALL] %s\n' "$destination"
        INSTALLED=$((INSTALLED + 1))
    else
        printf '[PLAN] %s -> %s (mode %s)\n' \
            "$relative" "$destination" "$mode"

        PLANNED=$((PLANNED + 1))
    fi
}

deploy_service() {
    local relative="$1"
    local filename

    filename="$(basename "$relative")"

    deploy_file \
        "$relative" \
        "/etc/systemd/system/$filename" \
        644
}

# ============================================================
# Shared MQTT configuration
# ============================================================

install_mqtt_config() {
    section "Shared MQTT Configuration"

    deploy_file \
        "mqtt/mqtt.env.example" \
        "/etc/mqtt.env" \
        600 \
        preserve
}

# ============================================================
# Wi-Fi telemetry
# ============================================================

install_wifi() {
    section "Wi-Fi Telemetry"

    deploy_file \
        "connectivity/wifi/wifi_rssi_mqtt.py" \
        "/usr/local/bin/wifi_rssi_mqtt.py" \
        755

    deploy_file \
        "connectivity/wifi/wifi.env.example" \
        "/etc/wifi.env" \
        600 \
        preserve

    deploy_service \
        "connectivity/wifi/wifi_rssi_mqtt.service"
}

# ============================================================
# Vodafone hotspot login
# ============================================================

install_vodafone() {
    section "Vodafone Hotspot Login"

    deploy_file \
        "connectivity/vodafone/vdf-login.py" \
        "/usr/local/bin/vdf-login.py" \
        755

    deploy_file \
        "connectivity/vodafone/vdf-login.env.example" \
        "/etc/vdf-login.env" \
        600 \
        preserve

    deploy_service \
        "connectivity/vodafone/vdf-login.service"

    deploy_service \
        "connectivity/vodafone/vdf-login.timer"

    log "The Vodafone login timer remains unactivated."
}

# ============================================================
# Witty Pi power management
# ============================================================

install_wittypi() {
    section "Witty Pi Power Management"

    deploy_file \
        "power-management/wittypi/wittyPi_mqtt.py" \
        "/usr/local/bin/wittyPi_mqtt.py" \
        755

    deploy_file \
        "power-management/wittypi/wittyPi.sh" \
        "/usr/local/bin/wittyPi.sh" \
        755

    deploy_service \
        "power-management/wittypi/wittypi-mqtt.service"

    if [[ ! -d /opt/wittypi ]]; then
        warn "Witty Pi vendor software is not installed."
    fi

    if [[ ! -d /opt/uwi ]]; then
        warn "UUGear Web Interface is not installed."
    fi

    warn "Review the known alarm controller issue before activation."

    log "Vendor software and UWI modifications require manual setup."
}

# ============================================================
# Cloudflare connectivity
# ============================================================

install_cloudflare() {
    section "Cloudflare Connectivity"

    deploy_service \
        "connectivity/cloudflare/cloudflared.service"

    deploy_service \
        "connectivity/cloudflare/cloudflared-mqtt.service"

    deploy_service \
        "connectivity/cloudflare/cloudflared-mqtts.service"

    deploy_file \
        "connectivity/cloudflare/config.yml.example" \
        "/etc/cloudflared/config.yml.example" \
        600 \
        preserve

    if ! command -v cloudflared >/dev/null 2>&1; then
        warn "Cloudflared is not installed."
    fi

    log "Configure tunnel credentials and proxy hostnames manually."
}

# ============================================================
# Zigbee2MQTT
# ============================================================

install_zigbee() {
    section "Zigbee2MQTT Integration"

    deploy_service \
        "zigbee/zigbee2mqtt.service"

    if [[ -d /opt/zigbee2mqtt/data ]]; then
        deploy_file \
            "zigbee/configuration.yaml.example" \
            "/opt/zigbee2mqtt/data/configuration.yaml.example" \
            600 \
            preserve
    else
        warn "Zigbee2MQTT data directory is unavailable."
        log "Install Zigbee2MQTT before deploying its configuration."
    fi

    if ! command -v node >/dev/null 2>&1; then
        warn "Node.js is not installed."
    fi

    if ! command -v npm >/dev/null 2>&1; then
        warn "npm is not installed."
    fi
}

# ============================================================
# Main
# ============================================================

printf '\n'
printf 'ARGUS Central Installer\n'
printf '=======================\n'
printf 'Repository: %s\n' "$REPO_DIR"
printf 'Hostname:   %s\n' "$(hostname)"
printf 'Component:  %s\n' "$COMPONENT"

if [[ "$APPLY" == true ]]; then
    printf 'Mode:       APPLY\n'

    printf '\nFiles may be installed or replaced on this system.\n'
    printf 'Existing configuration files will be preserved.\n'
    printf 'Type APPLY to continue: '

    read -r confirmation

    [[ "$confirmation" == "APPLY" ]] ||
        die "Installation cancelled"
else
    printf 'Mode:       DRY-RUN\n'
fi

section "Preflight Check"

bash "$SCRIPT_DIR/preflight.sh" ||
    die "Preflight check failed"

if selected wifi || selected wittypi || selected zigbee; then
    install_mqtt_config
fi

if selected wifi; then
    install_wifi
fi

if selected vodafone; then
    install_vodafone
fi

if selected wittypi; then
    install_wittypi
fi

if selected cloudflare; then
    install_cloudflare
fi

if selected zigbee; then
    install_zigbee
fi

# ============================================================
# Summary
# ============================================================

section "Installation Summary"

printf 'Component:       %s\n' "$COMPONENT"
printf 'Files installed: %d\n' "$INSTALLED"
printf 'Files unchanged: %d\n' "$UNCHANGED"
printf 'Configs kept:    %d\n' "$PRESERVED"
printf 'Files planned:   %d\n' "$PLANNED"

if [[ "$APPLY" == true ]]; then
    if [[ -d "$BACKUP_DIR" ]]; then
        printf 'Backup location: %s\n' "$BACKUP_DIR"
    fi

    printf '\nInstallation files deployed.\n'
    printf 'Review configuration files before activation.\n'
    printf 'Run systemctl daemon-reload manually when ready.\n'
else
    printf '\nDry-run completed. No files were installed.\n'
fi

printf '\nNo services were started, stopped or enabled.\n'
printf 'No network settings were changed.\n'
printf 'No packages were installed.\n'

exit 0
