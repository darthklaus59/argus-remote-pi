# ARGUS Remote Pi
<p align="center">
  <img src="assets/argus-logo.png" alt="ARGUS Remote Pi">
</p>
A Raspberry Pi based remote IoT gateway for autonomous operation
at locations without a conventional internet connection.

ARGUS combines public Wi-Fi connectivity, automated captive-portal
authentication, Cloudflare tunnels, MQTT communication, Zigbee
integration, battery-powered operation and local hardware control.

The project is designed for remote installations such as garages,
workshops and other unattended locations.

## Development Status

![Status](https://img.shields.io/badge/status-development-orange)
![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi-red)
![Language](https://img.shields.io/badge/language-Python-blue)
![Integration](https://img.shields.io/badge/integration-Home%20Assistant-blue)
![Protocol](https://img.shields.io/badge/protocol-MQTT-green)

The project is currently being prepared for its initial public release.
It is based on an existing operational installation.

## Features

### Network Connectivity

- Vodafone Hotspot and Homespot authentication.
- Automatic captive-portal discovery.
- Network readiness checks.
- Configurable network and HTTP retry mechanisms.
- Cloudflare tunnel readiness monitoring.
- Wi-Fi signal strength monitoring.
- Visible Wi-Fi network discovery.
- Remote manual Wi-Fi network selection.
- Independent Ethernet maintenance access.

### Cloudflare Connectivity

- Outbound Cloudflare tunnel.
- Local Cloudflare Access TCP proxies.
- MQTT transport without requiring inbound port forwarding.
- Support for MQTT and MQTT over TLS.
- Automatic service restart through systemd.

### Home Assistant Integration

- MQTT Discovery.
- Wi-Fi signal strength and network diagnostics.
- Active Wi-Fi connection and IP address reporting.
- Remote Wi-Fi network selection.
- System uptime and CPU temperature.
- MQTT heartbeat and availability reporting.
- Remote reboot and telemetry refresh commands.

### Power Management

Integration with the UUGear Witty Pi 4 power management board.

- Input and output voltage monitoring.
- Output current monitoring.
- Board and CPU temperature monitoring.
- Low-voltage and recovery threshold reporting.
- LiFePO4 battery state-of-charge estimation.
- Dynamic voltage-drop compensation.
- Configurable battery pack count.
- RTC and system time monitoring.
- Remote RTC and system time synchronization.

### Local Hardware Control

- Two configurable GPIO light channels.
- Active-low GPIO support.
- Local alarm state machine with edge-based alarm processing.
- Dynamic Zigbee2MQTT contact, tamper and motion sensor discovery.
- Direct processing of Zigbee sensor events on ARGUS.
- Home Assistant alarm panel state synchronization.
- Local hardware acknowledgement with MQTT panel disarm request.
- Local entry delay and GPIO siren activation.
- Alarm loop monitoring.
- Local acknowledgement button.
- Entry and exit grace periods.
- Limited siren runtime.
- MQTT-based alarm and light control.

### System Maintenance

- Operating system package update monitoring.
- Remote APT upgrade commands.
- Reboot requirement reporting.
- Cloudflared version reporting.
- UUGear Web Interface integration.
- Independent wired maintenance network.

### Zigbee Integration

- Zigbee2MQTT service integration.
- Shared MQTT authentication configuration.
- Remote integration of Zigbee devices with Home Assistant.

## Architecture

    Remote Installation
    +------------------------------------------+
    | Raspberry Pi                             |
    |                                          |
    | Vodafone Login                           |
    | Wi-Fi Monitoring                         |
    | Cloudflared                              |
    | Zigbee2MQTT                              |
    | Witty Pi MQTT Service                     |
    | Local GPIO Control                       |
    +--------------------+---------------------+
                         |
                  Vodafone Wi-Fi
                         |
                      Internet
                         |
                  Cloudflare Network
                         |
    +--------------------+---------------------+
    | Home Network                             |
    |                                          |
    | Cloudflare Tunnel                        |
    | MQTT Broker                              |
    | Home Assistant                           |
    +------------------------------------------+

An independent Ethernet connection provides local maintenance
access even when wireless connectivity is unavailable.

## Software Components

| Component | Version |
|-----------|---------|
| Vodafone Login | 5.0.0 |
| Wi-Fi RSSI MQTT | 6.2.4 |
| Witty Pi MQTT | 1.7.0 |
| Cloudflared | External dependency |
| Zigbee2MQTT | External dependency |
| Witty Pi Software | External dependency |

## Repository Structure

    argus-remote-pi/
    |
    +-- connectivity/
    |   +-- vodafone/
    |   +-- wifi/
    |   +-- cloudflare/
    |
    +-- power-management/
    |   +-- wittypi/
    |       +-- uwi/
    |
    +-- zigbee/
    +-- mqtt/
    +-- maintenance/
    |   +-- network/
    |
    +-- home-assistant/
    |   +-- dashboards/
    |   +-- automations/
    |
    +-- install/
    +-- docs/
    +-- CHANGELOG.md
    +-- README.md

Some directories are reserved for documentation and components
that are still under development.

## Configuration

Installation-specific credentials and network settings are stored
outside the source code.

| Configuration file | Purpose |
|--------------------|---------|
| /etc/mqtt.env | Shared MQTT configuration |
| /etc/wifi.env | Wi-Fi monitoring and selection |
| /etc/vdf-login.env | Vodafone authentication |
| /etc/cloudflared/config.yml | Cloudflare tunnel configuration |

Example environment files are provided in the corresponding
repository directories.

Actual credentials must never be committed to the repository.

## Local Network Ports

| Port | Purpose |
|------|---------|
| 18830 | Local MQTT TLS proxy |
| 18831 | Local MQTT TCP proxy |
| 20241 | Cloudflared readiness endpoint |
| 8000 | UUGear Web Interface WebSocket |

## MQTT Integration

The default MQTT topic namespace is:

    argus/#

Home Assistant discovery messages use:

    homeassistant/#

The MQTT namespace and device identifiers currently reflect
a single ARGUS installation.

## Hardware

The project integrates the following hardware components:

- Raspberry Pi
- UUGear Witty Pi 4
- LiFePO4 battery system
- Zigbee coordinator
- GPIO-controlled lighting
- Local alarm inputs and outputs

Hardware-specific requirements and GPIO assignments will be
documented separately.

## Documentation

- [Changelog](CHANGELOG.md)
- [Installation guide](docs/INSTALLATION.md)
- [Troubleshooting guide](docs/TROUBLESHOOTING.md)
- [MQTT topic reference](docs/MQTT-TOPICS.md)
- [System architecture](docs/ARCHITECTURE.md)
- [Hardware configuration](docs/HARDWARE.md)
- [Cloudflare connectivity](connectivity/cloudflare/README.md)
- [Zigbee2MQTT integration](zigbee/README.md)
- [Security considerations](docs/SECURITY.md)
- [UUGear WebSocket fix](power-management/wittypi/uwi/UWI-WEBSOCKET-FIX.md)
- [Development roadmap and future extensions](docs/ROADMAP.md)


## Security

The reference installation uses local Cloudflare TCP proxies.

MQTT TLS certificate verification is currently disabled in
the reference configuration. This requires further security
review before general deployment.

MQTT commands can trigger privileged system and hardware
operations. Access to command topics must be restricted
to authorized clients.

See docs/SECURITY.md for further information.

## Installation

Installation instructions and automated installation scripts
are currently under development.

Do not deploy the repository directly to an operational system
without reviewing its configuration and hardware requirements.

## License

This project is licensed under the MIT License.

See [LICENSE](LICENSE) for details.

Third-party software remains subject to its respective licenses.

## Acknowledgements

This project integrates several independent software and
hardware components:

- Raspberry Pi
- Home Assistant
- Eclipse Paho MQTT
- Cloudflare
- Zigbee2MQTT
- UUGear Witty Pi
- NetworkManager

ARGUS is an independent integration project and is not
officially affiliated with these projects or vendors.
