# ARGUS System Architecture

## 1. Overview

ARGUS is a remote Raspberry Pi based IoT gateway designed
for autonomous operation without a dedicated internet connection.

The architecture separates network connectivity, remote
communication, local hardware control, power management
and system maintenance.

## 2. Functional Architecture

    ARGUS Raspberry Pi
    |
    +-- Network Connectivity
    |   +-- NetworkManager
    |   +-- Vodafone Hotspot / Homespot
    |   +-- Captive Portal Authentication
    |   +-- Independent Maintenance Ethernet
    |
    +-- Remote Communication
    |   +-- Cloudflare Tunnel
    |   +-- Cloudflare MQTT TCP Proxy
    |   +-- Cloudflare MQTT TLS Proxy
    |
    +-- MQTT Applications
    |   +-- Wi-Fi RSSI MQTT
    |   +-- Witty Pi MQTT
    |   +-- Zigbee2MQTT
    |
    +-- Local Hardware
    |   +-- Witty Pi 4
    |   +-- LiFePO4 Battery
    |   +-- GPIO Lighting
    |   +-- Local Alarm Controller
    |   +-- Zigbee Coordinator
    |
    +-- Maintenance
        +-- SSH
        +-- UUGear Web Interface
        +-- System Update Management

## 3. Network Connectivity

NetworkManager manages the available wireless and wired
network connections.

The Vodafone login service handles captive-portal
authentication for supported Vodafone wireless networks.

The Wi-Fi MQTT service monitors wireless networks and
provides manual network selection through Home Assistant.

Automatic network selection is handled by NetworkManager,
not by the Wi-Fi MQTT service.

## 4. Vodafone Authentication

Component: vdf-login.py
Version: 5.0.0

The authentication helper includes:

- Wireless network identification.
- Cloudflare tunnel readiness checks.
- Network settling time.
- Captive-portal discovery.
- Vodafone session handling.
- Login request submission.
- Internet connectivity verification.
- Network and HTTP retry mechanisms.
- Diagnostic logging.

Authentication credentials are loaded from:

    /etc/vdf-login.env

The systemd service supports automatic restart on failure.
A separate systemd timer provides periodic execution.

## 5. Cloudflare Communication

ARGUS uses separate Cloudflare services for tunnel
connectivity and local MQTT TCP proxies.

| Service | Function |
|---------|----------|
| cloudflared.service | Cloudflare tunnel |
| cloudflared-mqtt.service | MQTT TCP proxy |
| cloudflared-mqtts.service | MQTT TLS proxy |

### MQTT Data Path

    Local MQTT Application
              |
              v
    127.0.0.1:18830
              |
              v
    Cloudflared Access TCP Proxy
              |
              v
    Cloudflare Network
              |
              v
    Remote Cloudflare Tunnel
              |
              v
    MQTT Broker
              |
              v
    Home Assistant

The reference Python MQTT applications use port 18830.

Port 18831 provides an additional TCP proxy.

Both proxies are bound to the local loopback interface.

The exact remote tunnel configuration depends on the
individual installation.

## 6. MQTT Applications

### Wi-Fi RSSI MQTT

Version: 6.2.4

Responsibilities:

- Wi-Fi monitoring.
- Signal strength reporting.
- Visible network discovery.
- Active connection reporting.
- IP address reporting.
- Manual wireless network selection.
- CPU temperature and uptime reporting.
- Heartbeat and availability reporting.
- Home Assistant MQTT Discovery.

### Witty Pi MQTT

Version: 1.7.0

Responsibilities:

- Witty Pi telemetry.
- Battery voltage and current monitoring.
- LiFePO4 state-of-charge estimation.
- RTC and system time management.
- GPIO light control.
- Local alarm state machine.
- Dynamic Zigbee2MQTT sensor discovery.
- Edge-based contact, motion and tamper processing.
- Home Assistant alarm panel synchronization.
- Local GPIO siren control and acknowledgement.
- Operating system update management.
- Home Assistant MQTT Discovery.

### Zigbee2MQTT

Responsibilities:

- Zigbee coordinator integration.
- Zigbee device communication.
- MQTT integration.
- Home Assistant integration.

Zigbee2MQTT is maintained as an external dependency.

## 7. Configuration Architecture

    /etc/mqtt.env
        |
        +-- wifi_rssi_mqtt.service
        +-- wittypi-mqtt.service
        +-- zigbee2mqtt.service

    /etc/wifi.env
        |
        +-- wifi_rssi_mqtt.service

    /etc/vdf-login.env
        |
        +-- vdf-login.service

    /etc/cloudflared/config.yml
        |
        +-- cloudflared.service

Zigbee2MQTT maps the shared MQTT credentials to its
application-specific environment variables.

The Zigbee2MQTT broker address remains part of its
own configuration.

## 8. Power Management

The UUGear Witty Pi 4 provides the hardware platform
for power management and RTC functionality.

The Witty Pi MQTT service extends this functionality
with remote telemetry, battery state estimation and
local hardware control.

The local alarm state machine is designed to operate
independently of remote MQTT commands.

Complete offline behavior still requires runtime
validation.

## 9. Independent Maintenance Network

A dedicated wired Ethernet connection provides
maintenance access independently of the wireless
internet connection.

Example maintenance network:

| Device | IPv4 address |
|--------|--------------|
| ARGUS Raspberry Pi | 192.168.50.1/24 |
| Maintenance computer | 192.168.50.2/24 |

No default gateway or DNS server is required on
this dedicated maintenance connection.

These addresses are examples and may be changed.

The maintenance connection must not replace the
wireless default internet route.

## 10. Service Management

Systemd manages the ARGUS application services.

Service restart policies provide recovery from
individual process failures.

The reference installation uses a mixture of native
systemd services and vendor-provided services.

Service startup ordering and recovery behavior
require further integration testing.

## 11. Security

Authentication credentials are stored outside
the repository.

MQTT command topics require appropriate broker-side
authorization.

TLS certificate verification is disabled in the
current reference configuration.

See [Security Considerations](SECURITY.md).

## 12. Validation Status

The architecture is based on an existing operational
reference installation.

Repository-specific configuration changes have been
reviewed against the original source export.

Full installation, offline operation, service recovery
and security validation remain pending.


## Local Alarm Edge Processing (v1.7.0)

ARGUS evaluates Zigbee sensor events directly on the remote
Raspberry Pi, reducing the dependency on individual
Home Assistant alarm automations.

```text
Zigbee Sensors
      |
      v
Zigbee2MQTT
      |
      v
MQTT Broker
      |
      v
ARGUS Local Alarm Controller
      |
      +-- Dynamic sensor discovery
      +-- Contact and motion evaluation
      +-- Tamper detection
      +-- Local entry delay
      +-- GPIO siren
      +-- Hardware acknowledgement
      |
      +<-> Home Assistant Alarm Panel
```

Home Assistant provides the supervisory alarm panel, while
ARGUS performs local alarm decisions and controls the siren.

The hardware acknowledgement button can also request
Home Assistant panel disarming through MQTT.

With the current remote MQTT broker architecture, Zigbee
sensor delivery still depends on network connectivity.

A future local MQTT broker architecture could further
improve autonomous operation during connectivity outages.

The controller is not a certified security or fire alarm system.
