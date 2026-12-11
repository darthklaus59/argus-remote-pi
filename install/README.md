# ARGUS Installation Components

## Python Reference Environment

| Component | Version |
|-----------|---------|
| Python | 3.13.5 |
| Paho MQTT | 2.1.0 |
| GPIOZero | 2.0.1 |
| lgpio | 0.2.2.0 |

The reference installation uses the system Python
interpreter:

    /usr/bin/python3

Python modules are available through the system-wide
Debian package directory:

    /usr/lib/python3/dist-packages/

## Dependency Management

The preferred installation method is the operating
system package manager.

The following files describe the dependencies:

| File | Purpose |
|------|---------|
| packages-apt.txt | Debian package dependencies |
| requirements.txt | Reference Python package versions |

The Python requirements file documents the reference
environment and is not intended for direct system-wide
pip installation.

Package versions may differ between operating system
releases.

## Dependency Verification

    /usr/bin/python3 --version

    /usr/bin/python3 -c "import paho.mqtt.client"
    /usr/bin/python3 -c "import gpiozero"
    /usr/bin/python3 -c "import lgpio"

## External Dependencies

The following components require separate installation:

- Cloudflared
- Zigbee2MQTT
- Node.js
- npm
- UUGear Witty Pi software
- UUGear Web Interface

## Installation Status

The automated ARGUS installer is under development.

See the central installation guide:

[Installation Guide](../docs/INSTALLATION.md)
