# ARGUS MQTT Topic Reference

## 1. Overview

ARGUS uses MQTT for telemetry, remote configuration,
system management, hardware control and Home Assistant
integration.

This document describes the MQTT interface of the
reference ARGUS Python applications and Zigbee2MQTT
integration.

## 2. MQTT Architecture

    ARGUS Applications
          |
    Local MQTT TLS Proxy
    127.0.0.1:18830
          |
    Cloudflare Network
          |
    Remote MQTT Broker
          |
    Home Assistant

An additional non-TLS MQTT proxy is available on
127.0.0.1:18831.

Authentication credentials are supplied through:

    /etc/mqtt.env

See [Cloudflare Connectivity](../connectivity/cloudflare/README.md).

## 3. Topic Namespaces

| Namespace | Purpose |
|-----------|---------|
| argus/status | Wi-Fi service availability |
| argus/wifi/# | Wireless connectivity |
| argus/command/# | Wi-Fi and system commands |
| argus/wittypi/# | Power and system management |
| argus/light/# | GPIO light control |
| argus/alarm/# | Alarm system |
| argus/bridge/# | Zigbee2MQTT bridge |
| homeassistant/# | Home Assistant Discovery |

Zigbee2MQTT shares the root namespace argus/#.

Topic names and Home Assistant device identifiers
are currently intended for a single ARGUS installation.

## 4. Direction and QoS Conventions

Direction is defined from the ARGUS application
perspective.

| Direction | Meaning |
|-----------|---------|
| OUT | Published by ARGUS |
| IN | Received by ARGUS |
| IN/OUT | Published and subscribed by ARGUS |

For incoming topics, QoS describes the subscription
QoS configured by the application.

For outgoing topics, QoS describes the publication
QoS configured by the application.

The actual delivery QoS also depends on the publisher,
broker and subscriber configuration.

## 5. Wi-Fi Service Availability

| Topic | Payload | QoS | Retain |
|-------|---------|-----|--------|
| argus/status | online / offline | 1 | Yes |
| argus/last_seen | Local timestamp with UTC offset | 1 | Yes |

Both topics are outgoing.

The MQTT Last Will publishes offline to argus/status.

Retained status messages must not be interpreted
as proof that telemetry is current.

Use last_seen to evaluate data freshness.

Timestamp format:

    %Y-%m-%dT%H:%M:%S%z

Example:

    2026-12-11T22:15:00+0100

The timestamp includes the local UTC offset.

## 6. Wi-Fi and System Telemetry

All topics in this section are outgoing.

| Topic | Payload | QoS | Retain |
|-------|---------|-----|--------|
| argus/version | Script version | 0 | Yes |
| argus/cpu_temperature | Temperature in °C | 0 | Yes |
| argus/uptime | System uptime text | 0 | Yes |
| argus/wifi/active | Active Wi-Fi connection | 0 | Yes |
| argus/wifi/rssi | Active connection signal | 0 | Yes |
| argus/wifi/ip | IP address | 0 | Yes |
| argus/wifi/networks | JSON array of visible networks | 0 | Yes |
| argus/wifi/select_state | Active selection | 0 | Yes |

CPU temperature is read from:

    /sys/class/thermal/thermal_zone0/temp

System uptime is published as the output of the
Linux uptime command.

### Visible Network List

The argus/wifi/networks topic contains a JSON array.

Example payload:

```json
[
  {
    "ssid": "Vodafone Hotspot",
    "rssi": 65,
    "channel": "6"
  },
  {
    "ssid": "Vodafone Homespot",
    "rssi": 48,
    "channel": "11"
  }
]
```

Each SSID appears only once in the list.
If multiple access points advertise the same SSID,
the entry with the strongest signal is selected.

The array is sorted by descending signal strength.

The rssi field contains an integer percentage.
The channel field is represented as a string.

Non-ASCII SSID characters are preserved in the
JSON payload.

An empty network list is represented by:

```json
[]
```

## 7. Access Point Telemetry

Individual access points are identified by their
SSID and BSSID.

Dynamic topic structure:

    argus/<clean_ssid>/<bssid>/rssi
    argus/<clean_ssid>/<bssid>/channel

| Topic suffix | Payload | QoS | Retain |
|--------------|---------|-----|--------|
| rssi | NetworkManager signal percentage | 0 | Yes |
| channel | Wi-Fi channel | 0 | Yes |

The SSID is normalized using the following rules:

- Convert to lowercase.
- Replace hyphens with underscores.
- Replace spaces with underscores.
- Remove exclamation marks.

Example:

    Vodafone Hotspot -> vodafone_hotspot

The BSSID is converted to lowercase and its colon
characters are removed.

Example:

    AA:BB:CC:DD:EE:FF -> aabbccddeeff

These normalization rules are used for both MQTT
telemetry and Home Assistant discovery identifiers.

Despite the rssi topic name, the signal value
obtained from NetworkManager SIGNAL is a percentage,
not a measured RSSI value in dBm.

Only access points matching the configured target
SSID filters are processed.

SSID filters are configured through:

    /etc/wifi.env

## 8. Wi-Fi Commands

All topics in this section are incoming.

| Topic | Payload | Subscription QoS |
|-------|---------|------------------|
| argus/command/wifi | Connection profile name | 0 |
| argus/command/refresh | PRESS | 0 |
| argus/command/reboot | PRESS | 0 |

The Wi-Fi command invokes manual NetworkManager
connection selection.

The refresh command requests updated telemetry.

The reboot command restarts the complete ARGUS
operating system.

Button payloads are evaluated without case sensitivity.

Wi-Fi profile names must match the configured
NetworkManager connection profiles.

## 9. Witty Pi Service Availability

| Topic | Payload | QoS | Retain |
|-------|---------|-----|--------|
| argus/wittypi/status | online / offline | 1 | Yes |
| argus/wittypi/last_seen | Local timestamp without UTC offset | 1 | Yes |

Both topics are outgoing.

The Witty Pi service has its own MQTT Last Will
and availability status, independent of the Wi-Fi
MQTT service.

Timestamp format:

    %Y-%m-%dT%H:%M:%S

Example:

    2026-12-11T22:15:00

Unlike the Wi-Fi heartbeat timestamp, this timestamp
does not include a UTC offset.

Consumers must interpret it using the configured
local timezone.

## 10. Witty Pi Power Telemetry

All topics in this section are outgoing.

| Topic | Payload / Unit |
|-------|----------------|
| argus/wittypi/vin | Input voltage, V |
| argus/wittypi/vout | Output voltage, V |
| argus/wittypi/iout | Output current, A |
| argus/wittypi/temperature | Witty Pi temperature, °C |
| argus/wittypi/cpu_temperature | CPU temperature, °C |
| argus/wittypi/low_voltage_threshold | Low-voltage threshold, V |
| argus/wittypi/recovery_voltage_threshold | Recovery threshold, V |
| argus/wittypi/battery_soc | Estimated battery charge, % |

All values in this section are published with
QoS 0 and retain enabled.

Voltage, current and temperature values are
formatted with two decimal places.

Battery state of charge is a software estimate
and does not replace independent battery protection.

## 11. Battery Pack Configuration

| Topic | Direction | Payload | QoS |
|-------|-----------|---------|-----|
| argus/wittypi/battery_packs/set | IN | 1 / 2 | 1 |
| argus/wittypi/battery_packs/state | IN/OUT | 1 / 2 | 0 / 1 |

The battery pack count accepts only the string
values 1 and 2.

A configuration change publishes the new state
with QoS 1 and retain enabled.

Periodic telemetry also publishes the state
with QoS 0 and retain enabled.

The state topic is subscribed with QoS 1.

This allows restoration of the retained battery
pack configuration after reconnecting to the broker.

The configured pack count must correspond to
the actual electrical battery configuration.

## 12. System Management Telemetry

All topics in this section are outgoing.

| Topic | Payload |
|-------|---------|
| argus/wittypi/version | Script version |
| argus/wittypi/cloudflared_version | Cloudflared version |
| argus/wittypi/uptime | System uptime |
| argus/wittypi/apt_updates | Available package update count |
| argus/wittypi/reboot_required | ON / OFF |
| argus/wittypi/system_time | Operating system time |
| argus/wittypi/rtc_time | Real-time clock time |

All topics in this section use QoS 0 and retain.

### System Time Format

The system time is formatted using:

    %Y-%m-%d %H:%M:%S %Z

The implementation uses a naive local datetime.
Consequently, the timezone abbreviation may be empty.

RTC time is returned by the Witty Pi utility.
If no value is returned, the payload is:

    Unknown

The exact RTC timestamp format depends on the
Witty Pi utility output.

## 13. System Management Commands

All topics in this section are incoming.

| Topic | Payload | Subscription QoS |
|-------|---------|------------------|
| argus/wittypi/command/reboot | PRESS | 0 |
| argus/wittypi/command/refresh | PRESS | 0 |
| argus/wittypi/command/apt_upgrade | PRESS | 1 |
| argus/wittypi/command/time_sync | PRESS | 0 |

Command payloads are evaluated without case
sensitivity.

### Refresh

Refreshes package update information, Witty Pi
telemetry and the service heartbeat.

### Package Upgrade

Starts the package upgrade worker asynchronously.

The worker is executed in a separate thread to
avoid blocking MQTT keepalive and alarm processing.

### Network Time Synchronization

Invokes the Witty Pi network time synchronization
function and refreshes telemetry.

### RTC to System

Copies the real-time clock value to the operating
system clock.

### System to RTC

Copies the operating system clock value to the
real-time clock.

### Reboot

Restarts the complete ARGUS operating system.

Both Python applications provide independent
reboot command topics.

## 14. GPIO Light Control

Namespace:

    argus/light/#

The reference implementation provides two independent
GPIO light channels with pure on/off control.

PWM, brightness and color control are not implemented.

### Channel Configuration

| Channel | GPIO (BCM) | Active LOW | Initial state |
|---------|------------|------------|---------------|
| light_1 | 27 | Yes | OFF |
| light_2 | 22 | Yes | OFF |

### MQTT Topics

| Topic | Direction | QoS | Retain |
|-------|-----------|-----|--------|
| argus/light/light_1/set | IN | 1 | No (recommended) |
| argus/light/light_1/state | OUT | 1 | Yes |
| argus/light/light_2/set | IN | 1 | No (recommended) |
| argus/light/light_2/state | OUT | 1 | Yes |

For incoming commands, retain is a publisher-side
setting rather than a subscription property.

### Accepted Command Payloads

| Action | Accepted values |
|--------|-----------------|
| Turn on | ON, TRUE, 1 |
| Turn off | OFF, FALSE, 0 |

Text payloads are stripped of surrounding whitespace
and evaluated without case sensitivity.

JSON objects containing a state field are also accepted.

Examples:

```json
{"state": "ON"}
```

```json
{"state": false}
```

```json
{"state": 1}
```

Invalid payloads are ignored.

### State Feedback

After processing a valid command, the controller
publishes the resulting logical output state:

    ON
    OFF

State publications use QoS 1 and retain enabled.

The logical state represents the GPIO output state,
not independent feedback from the connected lamp.

Both outputs are initialized to OFF when the
controller is created.

## 15. Alarm System Telemetry

All topics in this section are outgoing.

| Topic | Payload | QoS | Retain |
|-------|---------|-----|--------|
| argus/alarm/state | Alarm controller state | 1 | Yes |
| argus/alarm/siren/state | ON / OFF | 1 | Yes |
| argus/alarm/loop/state | ON / OFF | 1 | Yes |
| argus/alarm/button/state | ON / OFF | 1 | Yes |
| argus/alarm/grace/active | ON / OFF | 1 | Yes |

Alarm telemetry is published by the local
alarm controller.

### Alarm State Enumeration

| Payload | Meaning |
|---------|---------|
| idle | Controller idle |
| entry_delay | Entry delay active |
| intrusion | Intrusion alarm state |
| fire | Fire alarm state |
| tamper | Current-loop or external sensor tamper alarm state |

The alarm state and the actual siren output are
separate values.

An alarm state does not necessarily mean that the
siren output is currently active.

### Binary State Semantics

| State topic suffix | ON | OFF |
|--------------------|----|-----|
| siren/state | Siren active | Siren inactive |
| loop/state | Loop closed/intact | Loop open/broken |
| button/state | Button pressed | Button released |
| grace/active | Grace window active | Grace window inactive |

The current loop and button inputs use active-LOW
logic with internal pull-up resistors.

The siren output also uses active-LOW logic.

### Publication Behavior

The controller publishes a combined state signature
containing the alarm state, siren state, current-loop
state, button state and grace-window state.

Unchanged signatures are normally not published again.

Selected controller events force a complete state
publication.

All five state topics use QoS 1 and retain enabled.

The local alarm controller is not a certified
intrusion detection or life-safety system.

## 16. Alarm System Inputs

All topics in this section are incoming.

All subscriptions use QoS 1.

Incoming payloads are stripped of surrounding
whitespace and evaluated without case sensitivity.

### Siren Control

Topic:

    argus/alarm/siren/set

| Action | Accepted payloads |
|--------|-------------------|
| Activate | ON, TRUE, 1 |
| Deactivate | OFF, FALSE, 0 |

### Grace Window

Topic:

    argus/alarm/grace/start

Accepted payloads:

    PRESS, ON, TRUE, 1, START, OPEN

Invokes the local grace-window function.

### Door State

Topic:

    argus/alarm/door/state

| Event | Accepted payloads |
|-------|-------------------|
| Open | ON, OPEN, TRUE, 1 |
| Closed | OFF, CLOSED, CLOSE, FALSE, 0 |

### Motion Detection

Topic:

    argus/alarm/motion/state

Accepted detection payloads:

    ON, DETECTED, OCCUPIED, TRUE, 1

The inspected message handler does not define
a corresponding motion-clear action.

### Fire Alarm Input

Topic:

    argus/alarm/fire/state

| Event | Accepted payloads |
|-------|-------------------|
| Alarm | ON, FIRE, SMOKE, TRUE, 1 |
| Clear | OFF, CLEAR, FALSE, 0 |

This interface is not a certified fire detection
or life-safety system.

### Alarm Acknowledgement

Topic:

    argus/alarm/command/reset

Accepted payloads:

    PRESS, RESET, DISARM

Invokes the local acknowledge-or-disarm function.

The resulting state depends on the internal
alarm controller logic.


### External Tamper Sensor

    argus/alarm/tamper/state

| Condition | Accepted payloads |
|---|---|
| Tamper active | ON, TAMPER, OPEN, TRUE, 1 |
| Tamper cleared | OFF, CLEAR, CLOSED, FALSE, 0 |

External tamper events are evaluated directly by the local
alarm controller, independently of the armed/disarmed panel state.

Subscription QoS: 1.

### Home Assistant Alarm Panel State

    argus/alarm/panel/state

The local controller receives the current Home Assistant alarm
panel state through this topic.

Recognized armed states:

- armed_away
- armed_home
- armed_night
- armed_vacation
- armed_custom_bypass
- pending
- triggered

Door and motion events initiate the local entry delay only
when the panel is in one of these states.

Subscription QoS: 1.

### Local Panel Disarm Request

    argus/alarm/panel/command

| Payload | QoS | Retained |
|---|---|---|
| DISARM | 1 | No |

Local acknowledgement requests Home Assistant panel disarming
through this topic.

An active fire alarm prevents acknowledgement and suppresses
the panel disarm request.

Home Assistant automations are required to synchronize the
panel state and process the disarm request.

### Dynamic Zigbee2MQTT Sensor Discovery

    argus/bridge/devices

The controller parses the Zigbee2MQTT device inventory and
automatically discovers devices exposing the following properties:

| Property | Local function |
|---|---|
| contact | Door/contact monitoring |
| tamper | External sabotage detection |
| occupancy | Motion detection |

The controller subscribes dynamically to:

    argus/<friendly_name>

Device subscription QoS: 1.

Contact state transitions are evaluated as door opening or
closing events. The first received contact state establishes
the initial baseline.

Active tamper and occupancy events are evaluated according
to the local alarm state machine.

Dynamic device subscriptions are restored after MQTT reconnection.

### Local Alarm Processing

The alarm decision is performed on ARGUS rather than requiring
a Home Assistant automation for each Zigbee sensor event.

The local controller manages:

- Armed-state evaluation.
- 30-second garage grace window.
- 30-second entry delay.
- GPIO siren activation.
- Local hardware acknowledgement.
- Intrusion alarm latching.
- 180-second siren runtime limit.

The existing remote MQTT broker architecture still requires
network connectivity for Zigbee MQTT event delivery.

Local alarm processing does not yet provide fully autonomous
Zigbee operation during an internet outage.

### Simplified Time Synchronization

Witty Pi MQTT v1.7.0 provides a single network time
synchronization command:

    argus/wittypi/command/time_sync

The Home Assistant entity is named:

    Witty Pi Sync Network Time

The previous individual RTC-to-system and system-to-RTC
MQTT commands have been intentionally removed.


## 17. Zigbee2MQTT Integration

Zigbee2MQTT uses the configured base topic:

    argus

Typical topic structures:

    argus/bridge/#
    argus/<friendly_name>
    argus/<friendly_name>/set
    argus/<friendly_name>/get

Device-specific payloads depend on the paired
Zigbee devices and their supported features.

Avoid device names that conflict with the
ARGUS application namespaces.

See [Zigbee2MQTT Integration](../zigbee/README.md).

## 18. Home Assistant Discovery

Discovery prefix:

    homeassistant

Discovery messages use the general structure:

    homeassistant/<component>/<unique_id>/config

The Python applications provide discovery
configurations for the following entity types:

- Sensors
- Binary sensors
- Select entities
- Buttons
- Lights
- Switches

Discovery payloads contain JSON configuration data.

The inspected discovery publications use QoS 0
and retain enabled.

Example discovery topics:

    homeassistant/sensor/argus_script_version/config
    homeassistant/sensor/argus_cpu_temperature/config
    homeassistant/select/argus_raspberry_pi_wifi_select/config
    homeassistant/binary_sensor/argus_status/config
    homeassistant/sensor/argus_witty_vin/config
    homeassistant/sensor/argus_witty_battery_soc/config
    homeassistant/switch/argus_alarm_siren/config
    homeassistant/sensor/argus_alarm_state/config

Home Assistant entity IDs may differ from
the MQTT discovery unique IDs.

## 19. Retained Messages

Retained telemetry allows newly connected
subscribers to receive the most recent values.

The retained battery pack state is also used
for configuration restoration.

Do not retain one-shot command messages.

Retained commands may be delivered again when
an application reconnects or subscribes.

This is particularly important for:

- System reboot
- Package upgrades
- Clock synchronization
- Manual network selection
- Siren control
- Alarm acknowledgement

Alarm input state retention must be reviewed
separately according to the required behavior
after reconnecting.

QoS 1 may result in duplicate message delivery.
It does not guarantee exactly-once execution.

## 20. Security and Access Control

MQTT command topics can control privileged
operating system functions and physical hardware.

Use broker-side access control to restrict
publication to authorized clients.

Separate telemetry access from command access
where possible.

Protect retained configuration topics against
unauthorized modification.

Do not expose MQTT command namespaces to
untrusted clients.

The reference applications currently disable
MQTT TLS certificate verification.

See [Security Considerations](SECURITY.md).

## 21. Source References

The application MQTT interface is implemented in:

    connectivity/wifi/wifi_rssi_mqtt.py
    power-management/wittypi/wittyPi_mqtt.py

Zigbee2MQTT configuration:

    zigbee/configuration.yaml.example

The source code remains authoritative if
implementation details change.

## 22. Validation Status

This document is based on the MQTT topic
definitions, publish calls, subscriptions and
message handlers of the ARGUS reference code.

Verified from the inspected source code:

- MQTT topic definitions and command subscriptions.
- Visible network JSON payload and publication settings.
- Access-point signal representation and SSID normalization.
- Wi-Fi and Witty Pi heartbeat timestamp formats.
- Light channel identifiers and accepted command payloads.
- Alarm state enumeration and binary state polarity.

Remaining verification items:

- Active Wi-Fi signal representation.
- Exact RTC utility timestamp format.
- Complete Home Assistant discovery configuration.
- Runtime behavior after MQTT reconnection.
- Alarm controller concurrency and safety behavior.

No operational hardware commands were executed
during preparation of this document.
