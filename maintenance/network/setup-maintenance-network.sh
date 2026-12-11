#!/usr/bin/env bash

# ARGUS - Independent Ethernet Maintenance Network
# Version: 1.0.0
#
# Creates two NetworkManager Ethernet profiles.
# Existing profiles are not overwritten.
# Profiles are not explicitly activated by this script.

set -euo pipefail

# Configuration

INTERFACE="${INTERFACE:-eth0}"

MAINTENANCE_PROFILE="${MAINTENANCE_PROFILE:-argus-maintenance}"
MAINTENANCE_ADDRESS="${MAINTENANCE_ADDRESS:-192.168.50.1/24}"
MAINTENANCE_PRIORITY="${MAINTENANCE_PRIORITY:-10}"

HOME_PROFILE="${HOME_PROFILE:-argus-home}"
HOME_ADDRESS="${HOME_ADDRESS:-192.168.178.134/24}"
HOME_GATEWAY="${HOME_GATEWAY:-192.168.178.1}"
HOME_DNS="${HOME_DNS:-192.168.178.1}"
HOME_PRIORITY="${HOME_PRIORITY:--999}"

# Prerequisites

if [[ "$EUID" -ne 0 ]]; then
    echo "ERROR: Run this script as root."
    exit 1
fi

if ! command -v nmcli >/dev/null 2>&1; then
    echo "ERROR: NetworkManager (nmcli) is required."
    exit 1
fi

if ! ip link show "$INTERFACE" >/dev/null 2>&1; then
    echo "ERROR: Interface $INTERFACE does not exist."
    exit 1
fi

if [[ "$MAINTENANCE_PROFILE" == "$HOME_PROFILE" ]]; then
    echo "ERROR: Profile names must be different."
    exit 1
fi

# Check existing profiles

for PROFILE in "$MAINTENANCE_PROFILE" "$HOME_PROFILE"; do
    if nmcli connection show "$PROFILE" >/dev/null 2>&1; then
        echo "ERROR: Profile '$PROFILE' already exists."
        echo "Existing profiles will not be overwritten."
        exit 1
    fi
done

# Display configuration

echo "ARGUS Ethernet Network Setup"
echo
echo "Interface: $INTERFACE"
echo
echo "Maintenance profile: $MAINTENANCE_PROFILE"
echo "Address: $MAINTENANCE_ADDRESS"
echo "Priority: $MAINTENANCE_PRIORITY"
echo
echo "Home profile: $HOME_PROFILE"
echo "Address: $HOME_ADDRESS"
echo "Gateway: $HOME_GATEWAY"
echo "DNS: $HOME_DNS"
echo "Priority: $HOME_PRIORITY"
echo
echo "NetworkManager may automatically activate new profiles."
echo "Run this setup from a local console if possible."
echo

read -r -p "Create both profiles? [y/N] " CONFIRM

case "$CONFIRM" in
    y|Y|yes|YES) ;;
    *)
        echo "Setup cancelled."
        exit 0
        ;;
esac

# Maintenance Ethernet profile

nmcli connection add \
    type ethernet \
    ifname "$INTERFACE" \
    con-name "$MAINTENANCE_PROFILE" \
    connection.autoconnect no \
    connection.autoconnect-priority "$MAINTENANCE_PRIORITY" \
    ipv4.method manual \
    ipv4.addresses "$MAINTENANCE_ADDRESS" \
    ipv4.never-default yes \
    ipv6.method disabled

# Home Ethernet profile

nmcli connection add \
    type ethernet \
    ifname "$INTERFACE" \
    con-name "$HOME_PROFILE" \
    connection.autoconnect no \
    connection.autoconnect-priority "$HOME_PRIORITY" \
    ipv4.method manual \
    ipv4.addresses "$HOME_ADDRESS" \
    ipv4.gateway "$HOME_GATEWAY" \
    ipv4.dns "$HOME_DNS" \
    ipv4.never-default no \
    ipv6.method auto

# Enable automatic connection selection

nmcli connection modify "$HOME_PROFILE" \
    connection.autoconnect yes

nmcli connection modify "$MAINTENANCE_PROFILE" \
    connection.autoconnect yes

# Verification

echo
echo "Created NetworkManager profiles:"
echo

nmcli -f NAME,TYPE,DEVICE,AUTOCONNECT,AUTOCONNECT-PRIORITY \
    connection show

echo
echo "Setup completed."
echo
echo "Manual activation:"
echo "  nmcli connection up \"$MAINTENANCE_PROFILE\""
echo "  nmcli connection up \"$HOME_PROFILE\""
echo
echo "Existing network profiles have not been modified."
