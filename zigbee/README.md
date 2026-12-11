# ARGUS Zigbee2MQTT Integration

## Overview

Zigbee2MQTT connects local Zigbee devices to the remote
MQTT broker through the Cloudflare MQTT TLS proxy.

## Reference Installation

| Component | Version / Configuration |
|-----------|-------------------------|
| Zigbee2MQTT | 2.14.3 |
| Node.js | 22.24.0 |
| npm | 10.9.9 |
| Configuration schema | 5 |
| Coordinator | Texas Instruments CC2531 |
| Adapter | zstack |
| Zigbee channel | 11 |
| MQTT base topic | argus |
| MQTT broker | mqtts://127.0.0.1:18830 |
| Frontend port | 8080 |

## Configuration

The supplied configuration template is:

    configuration.yaml.example

The target configuration file is:

    /opt/zigbee2mqtt/data/configuration.yaml

Identify the coordinator using:

    ls -l /dev/serial/by-id/

Replace the coordinator placeholder with the actual
serial device path.

MQTT credentials are supplied through /etc/mqtt.env
by the systemd service.

## MQTT Namespace

Zigbee2MQTT shares the ARGUS MQTT namespace:

    argus/#

Typical Zigbee2MQTT topics:

    argus/bridge/#
    argus/<friendly_name>
    argus/<friendly_name>/set
    argus/<friendly_name>/get

Avoid device names that conflict with existing
ARGUS application topics.

## Network Migration

The GENERATE settings in the configuration template
are intended for new Zigbee networks.

Preserve existing network parameters when migrating
an operational installation.

Back up the complete Zigbee2MQTT data directory:

    /opt/zigbee2mqtt/data/

Never commit operational configuration files,
network keys or coordinator backups to Git.

## Web Interface

The frontend listens on port 8080.

Local maintenance access:

    http://192.168.50.1:8080

Remote access is provided through the Cloudflare tunnel.

The maintenance IP address is an example.

## Diagnostics

    systemctl status zigbee2mqtt.service
    journalctl -u zigbee2mqtt.service -n 100 --no-pager
    journalctl -u zigbee2mqtt.service -f

## Security

The reference configuration disables MQTT TLS
certificate verification.

The systemd service also disables Node.js TLS
certificate verification.

The frontend listens on all network interfaces.

These settings require review before general deployment.

See [Security Considerations](../docs/SECURITY.md).

## Validation

The configuration template is based on the operational
ARGUS reference installation.

YAML syntax validation has passed.
Application-level and runtime validation remain pending.
