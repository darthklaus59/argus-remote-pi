# ARGUS Hardware

## Reference Hardware

| Component | Description |
|-----------|-------------|
| Raspberry Pi | Main system controller |
| UUGear Witty Pi 4 | Power management and RTC |
| LiFePO4 battery | Independent power supply |
| Zigbee coordinator | Local Zigbee network |
| Wi-Fi interface | Internet connectivity |
| Ethernet interface | Independent maintenance access |
| GPIO relay interfaces | Lighting and alarm control |

## Raspberry Pi

The Raspberry Pi runs the ARGUS application services,
NetworkManager, Cloudflared and Zigbee2MQTT.

The software requires a Linux-based operating system
with systemd and Python 3.

## Witty Pi 4

The Witty Pi board provides power management,
real-time clock functionality and electrical telemetry.

The vendor software is installed under:

    /opt/wittypi

The ARGUS MQTT service extends the vendor software
with remote monitoring and control.

## Battery Management

The software supports LiFePO4 battery configurations:

| Pack count | Nominal voltage |
|------------|-----------------|
| 1 | 12.8 V |
| 2 | 25.6 V |

These values describe the software configuration.
Electrical compatibility with the actual power supply
and Witty Pi hardware must be verified separately.

Battery state of charge is estimated using voltage
measurements and dynamic voltage-drop compensation.

The calculated state of charge is an estimate,
not a direct measurement of remaining battery capacity.

## GPIO Configuration

The reference implementation uses BCM GPIO numbering.

| GPIO | Direction | Function | Active state |
|------|-----------|----------|--------------|
| 27 | Output | Light channel 1 | LOW |
| 22 | Output | Light channel 2 | LOW |
| 23 | Input | Local alarm acknowledgement | LOW |
| 24 | Input | Alarm current loop | LOW |
| 25 | Output | Siren control | LOW |

Both lighting channels are configured with an initial
logical state of OFF.

GPIO assignments are defined in:

    power-management/wittypi/wittyPi_mqtt.py

## Alarm Timing

| Parameter | Default |
|-----------|---------|
| Grace period | 30 seconds |
| Entry delay | 30 seconds |
| Maximum siren runtime | 180 seconds |

The local alarm state machine is implemented in Python.

## Electrical Safety

Raspberry Pi GPIO signals operate at 3.3 V.

External loads require suitable driver circuits,
relay interfaces or other appropriate protection.

Do not connect battery voltage or high-current loads
directly to Raspberry Pi GPIO pins.

Verify relay polarity, startup behavior and GPIO
assignments before connecting external hardware.

The software alarm is not a certified security
or life-safety system.

## Network Interfaces

| Interface | Function |
|-----------|----------|
| wlan0 | Wireless internet connection |
| eth0 | Wired maintenance connection |

The maintenance interface can operate independently
of the wireless internet connection.

## Hardware Validation

The GPIO assignments and timing parameters are based
on the reference source code.

Detailed electrical schematics, battery capacity,
power supply specifications and coordinator hardware
documentation remain to be added.
