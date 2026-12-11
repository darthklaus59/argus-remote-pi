# ARGUS Installation Guide

## 1. Installation Status

ARGUS is currently under development.

This guide describes the intended manual installation
procedure based on the operational reference system.

The complete installation procedure has not yet been
validated on a clean Raspberry Pi installation.

Do not overwrite an existing operational installation
without creating a complete backup.

## 2. Prerequisites

### Hardware

- Raspberry Pi
- Wireless network interface
- Ethernet interface
- UUGear Witty Pi 4
- Compatible power supply or battery system
- Zigbee coordinator
- Suitable GPIO interfaces for external hardware

See [Hardware Configuration](HARDWARE.md).

### Operating System

A Debian-based Raspberry Pi operating system with:

- systemd
- NetworkManager
- Python 3
- SSH
- Git

The reference installation uses a 64-bit operating system.

### External Software

The following components must be installed separately:

- Cloudflared
- UUGear Witty Pi software
- UUGear Web Interface
- Zigbee2MQTT
- Node.js and npm

## 3. Installation Order

The recommended installation sequence is:

1. Prepare the operating system.
2. Install required dependencies.
3. Configure the maintenance Ethernet connection.
4. Configure wireless network profiles.
5. Install and configure Cloudflared.
6. Configure shared MQTT credentials.
7. Install the Vodafone authentication helper.
8. Install the Wi-Fi MQTT service.
9. Install the Witty Pi vendor software.
10. Install the Witty Pi MQTT service.
11. Install and configure Zigbee2MQTT.
12. Configure Home Assistant.
13. Validate individual services.
14. Test autonomous operation and recovery.

## 4. Operating System Dependencies

Install the basic operating system packages:

    sudo apt update

    sudo apt install \
        python3 \
        python3-pip \
        python3-venv \
        network-manager \
        openssh-server \
        git \
        curl

Additional hardware-specific packages may be required.

Python dependencies are listed in:

    install/requirements.txt

The supplied systemd services currently use:

    /usr/bin/python3

Python dependencies must therefore be available to
that interpreter, or the service definitions must
be adapted to use a dedicated virtual environment.

Do not bypass operating system package protection
without reviewing the consequences.

The final Python dependency installation method
remains to be validated.

## 5. Maintenance Network

Configure independent Ethernet maintenance access
before testing public Wi-Fi connectivity.

See:

[Maintenance Network](../maintenance/network/README.md)

The supplied setup script creates two Ethernet profiles:

- argus-maintenance
- argus-home

Review the example IP addresses before execution.

Windows PowerShell scripts are provided for switching
between the maintenance and home network configurations.

## 6. Wireless Network Profiles

Configure the required wireless networks using
NetworkManager.

The reference installation supports:

- Home Wi-Fi
- Vodafone Hotspot
- Vodafone Homespot

The configured connection profile names must match
the names used by the Wi-Fi MQTT service.

Inspect available profiles:

    nmcli connection show

Inspect wireless networks:

    nmcli device wifi list

## 7. Cloudflare Connectivity

Install Cloudflared using the appropriate package
for the target operating system and architecture.

Configure the remote access tunnel and the MQTT
broker tunnel endpoints.

See:

[Cloudflare Connectivity](../connectivity/cloudflare/README.md)

The ARGUS configuration template is:

    connectivity/cloudflare/config.yml.example

Target configuration:

    /etc/cloudflared/config.yml

Replace all placeholders before starting the service.

The local endpoints are:

| Port | Purpose |
|------|---------|
| 18830 | MQTT TLS proxy |
| 18831 | MQTT TCP proxy |
| 20241 | Tunnel readiness and metrics |

Verify the installed Cloudflared binary path against
the supplied systemd service definitions.

## 8. Shared MQTT Configuration

Create the shared MQTT environment file:

    sudo install -m 600 \
        mqtt/mqtt.env.example \
        /etc/mqtt.env

Edit the configuration:

    sudoedit /etc/mqtt.env

Required variables:

    MQTT_BROKER
    MQTT_PORT
    MQTT_USERNAME
    MQTT_PASSWORD

The example broker endpoint is:

    127.0.0.1:18830

Never commit the completed environment file to Git.

## 9. Vodafone Authentication

Source files:

    connectivity/vodafone/

Install the Python script:

    sudo install -m 755 \
        connectivity/vodafone/vdf-login.py \
        /usr/local/bin/vdf-login.py

Install the environment template:

    sudo install -m 600 \
        connectivity/vodafone/vdf-login.env.example \
        /etc/vdf-login.env

Configure the Vodafone credentials:

    sudoedit /etc/vdf-login.env

Install the systemd service:

    sudo install -m 644 \
        connectivity/vodafone/vdf-login.service \
        /etc/systemd/system/

An optional periodic timer is also provided.

The timer should only be enabled after validating
the authentication and recovery behavior.

## 10. Wi-Fi MQTT Service

Source files:

    connectivity/wifi/

Install the Python script:

    sudo install -m 755 \
        connectivity/wifi/wifi_rssi_mqtt.py \
        /usr/local/bin/wifi_rssi_mqtt.py

Install the Wi-Fi configuration:

    sudo install -m 600 \
        connectivity/wifi/wifi.env.example \
        /etc/wifi.env

Configure the monitored SSIDs and manually
selectable NetworkManager profiles:

    sudoedit /etc/wifi.env

Install the systemd service:

    sudo install -m 644 \
        connectivity/wifi/wifi_rssi_mqtt.service \
        /etc/systemd/system/

## 11. Witty Pi Integration

Install the official UUGear Witty Pi software before
installing the ARGUS extension.

The reference installation uses:

    /opt/wittypi

Install the ARGUS scripts:

    sudo install -m 755 \
        power-management/wittypi/wittyPi_mqtt.py \
        /usr/local/bin/wittyPi_mqtt.py

    sudo install -m 755 \
        power-management/wittypi/wittyPi.sh \
        /usr/local/bin/wittyPi.sh

Install the systemd service:

    sudo install -m 644 \
        power-management/wittypi/wittypi-mqtt.service \
        /etc/systemd/system/

Review GPIO assignments and electrical compatibility
before starting the Witty Pi MQTT service.

## 12. UUGear Web Interface

Install the official UUGear Web Interface separately.

The reference installation uses:

    /opt/uwi

See the supplied WebSocket modification:

[UUGear WebSocket Fix](../power-management/wittypi/uwi/UWI-WEBSOCKET-FIX.md)

## 13. Zigbee2MQTT

Install Zigbee2MQTT and its required Node.js runtime.

The reference installation uses:

    /opt/zigbee2mqtt

See:

[Zigbee2MQTT Integration](../zigbee/README.md)

Review and adapt the configuration template before
installing it on the target system.

Install the systemd service:

    sudo install -m 644 \
        zigbee/zigbee2mqtt.service \
        /etc/systemd/system/

Do not replace an existing Zigbee network configuration
with generated network parameters.

## 14. Cloudflare Systemd Services

After configuring the tunnel and proxy hostnames,
install the three Cloudflare service definitions:

    sudo install -m 644 \
        connectivity/cloudflare/cloudflared.service \
        connectivity/cloudflare/cloudflared-mqtt.service \
        connectivity/cloudflare/cloudflared-mqtts.service \
        /etc/systemd/system/

Reload systemd:

    sudo systemctl daemon-reload

## 15. Service Validation

Start and validate services individually.

For each service, inspect its status and logs
before enabling automatic startup.

Example:

    sudo systemctl start cloudflared.service

    systemctl status cloudflared.service

    journalctl -u cloudflared.service -n 100 --no-pager

Enable automatic startup only after successful
validation.

    sudo systemctl enable cloudflared.service

Apply the same procedure to the required ARGUS
services.

Do not start hardware control services until the
connected hardware has been verified.

## 16. Home Assistant Integration

Configure the remote MQTT broker and the
Home Assistant MQTT integration.

The reference MQTT namespace is:

    argus/#

MQTT Discovery uses:

    homeassistant/#

Verify that the expected devices and entities
appear in Home Assistant.

The current MQTT namespace and device identifiers
are intended for a single ARGUS installation.

## 17. Final Validation Checklist

- [ ] Independent Ethernet maintenance access
- [ ] Wireless network connectivity
- [ ] Vodafone captive-portal authentication
- [ ] Cloudflare tunnel connectivity
- [ ] MQTT TCP proxy
- [ ] MQTT TLS proxy
- [ ] Cloudflare readiness endpoint
- [ ] Wi-Fi MQTT telemetry
- [ ] Witty Pi telemetry
- [ ] Battery state estimation
- [ ] GPIO light control
- [ ] Local alarm operation
- [ ] Zigbee2MQTT connectivity
- [ ] Home Assistant discovery
- [ ] Remote SSH access
- [ ] Remote web interfaces
- [ ] Recovery after internet interruption
- [ ] Recovery after reboot
- [ ] Offline hardware operation
- [ ] Security and access control review

## 18. Security

Review all security considerations before deployment:

[Security Considerations](SECURITY.md)

The current reference configuration disables MQTT TLS
certificate verification.

Privileged MQTT command topics require appropriate
broker-side access control.

## 19. Automated Installation

ARGUS provides three installation and verification scripts
in the install directory.

| Script | Purpose |
|--------|---------|
| preflight.sh | Read-only prerequisite checks |
| install.sh | Deployment of ARGUS files |
| verify.sh | Read-only installation verification |

### Step 1: Preflight Check

    ./install/preflight.sh

Review all warnings before proceeding.

### Step 2: Simulate Installation

    ./install/install.sh --dry-run

Dry-run is the default mode.

No files are installed and no services are activated.

### Step 3: Apply Installation

    sudo ./install/install.sh --apply --all

Explicit confirmation is required.

Existing configuration files are preserved.
Changed program files are backed up before replacement.

Backups are stored under:

    /var/backups/argus/

Existing systemd unit files may also be replaced.
Review the dry-run output carefully before applying changes.

### Step 4: Manual Configuration

Configure MQTT credentials, Wi-Fi profiles, Vodafone
credentials, Cloudflare endpoints and Zigbee2MQTT settings
as required.

Install all required operating system packages and
third-party software separately.

The installer does not configure network interfaces
or install third-party software.

### Step 5: Manual Service Activation

After reviewing all configuration files:

    sudo systemctl daemon-reload

Start and enable the required services individually
as described in this guide.

### Step 6: Installation Verification

    ./install/verify.sh --all

Individual components can also be selected:

    ./install/verify.sh --component wifi

### Supported Components

- wifi
- vodafone
- wittypi
- cloudflare
- zigbee
- all

### Validation Status

The preflight check, installer dry-run and verification
script have been tested on a separate Debian 13
Raspberry Pi development system.

The actual deployment mode has not yet been validated.

A complete installation on a clean target system
and hardware-specific runtime validation remain pending.

The known alarm controller concurrency issue must be
resolved before production deployment of the Witty Pi
MQTT component.
