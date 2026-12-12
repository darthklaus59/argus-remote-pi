# Changelog

All notable changes to the ARGUS project will be documented here.

## [Unreleased]

### Witty Pi MQTT Controller v1.7.0

#### Added

- Dynamic Zigbee2MQTT sensor discovery through the bridge devices topic.
- Direct processing of Zigbee contact, tamper and occupancy messages.
- Local alarm evaluation and GPIO siren activation.
- Home Assistant alarm panel state synchronization.
- MQTT panel disarm requests initiated by the local acknowledgement button.
- External tamper sensor support.
- Door closure handling and intrusion alarm latching.
- Automatic restoration of dynamic MQTT subscriptions after reconnection.

#### Changed

- Intrusion detection now respects the synchronized alarm panel state.
- Entry delay and siren control are evaluated directly on the ARGUS device.
- Reduced dependency on Home Assistant automation processing.
- Extended alarm status logging with panel state information.
- Simplified time synchronization to a single network time command.
- Removed individual RTC-to-system and system-to-RTC MQTT commands.

#### Fixed

- Prevented recursive acquisition of the alarm lock during active fire
  alarm acknowledgement.

#### Tests

- Extended alarm acknowledgement regression tests from three to five.
- Verified MQTT DISARM payload, QoS and non-retained publication.
- Verified that active fire alarms suppress panel disarm requests.
- Verified local acknowledgement without an MQTT client.
- Verified entry delay cancellation.
- All five automated regression tests passed.

#### Limitations

- Zigbee sensor processing currently requires an available MQTT broker.
- Home Assistant panel synchronization requires additional automations.
- Fully autonomous operation during an internet outage requires a local
  MQTT broker or an equivalent local messaging architecture.
- Hardware and integration regression testing remains pending.

### Fixed

- Witty Pi MQTT 1.6.5: Fixed a deadlock when acknowledging
  an alarm while the fire sensor remains active.
- Moved MQTT alarm state publication outside the alarm lock.
- Preserved the existing alarm acknowledgement behavior.
- Added three automated regression tests covering intrusion
  acknowledgement, active fire acknowledgement and operation
  without an MQTT client.
- All three regression tests passed on Debian 13 with Python 3.13.5.



### Initial Source Baseline

- Vodafone Login 5.0.0
- Wi-Fi RSSI MQTT 6.2.3
- Witty Pi MQTT 1.6.3

### Added

- Read-only installation preflight script.
- Modular installer with dry-run enabled by default.
- Explicit confirmation before file deployment.
- Preservation of existing configuration files.
- Backup of replaced program files and systemd units.
- Read-only installation verification script.
- Debian 13 development-system validation of installation checks.


- Modular repository structure.
- Central project README.
- Security documentation.
- Shared MQTT environment configuration template.
- Vodafone authentication configuration template.
- Wi-Fi configuration template.
- Systemd service and timer definitions.
- Python dependency list.
- UUGear WebSocket fix documentation.
- Independent Ethernet maintenance network documentation.
- Configurable NetworkManager setup script for home and maintenance profiles.
- Parameterized Windows PowerShell scripts for maintenance and home network switching.
- Cloudflare tunnel configuration template.
- Cloudflare connectivity and remote access documentation.
- Zigbee2MQTT configuration template and integration documentation.
- Central manual installation guide and validation checklist.
- Troubleshooting guide based on reference system diagnostics and connectivity testing.
- MQTT topic reference including payloads, QoS, retained messages and command interfaces.
- Zigbee2MQTT operational data exclusions.
- Explicit Cloudflare metrics listener configuration.

### Changed

#### Wi-Fi RSSI MQTT 6.2.4

- Made MQTT broker and port configurable.
- Externalized monitored SSIDs.
- Externalized manually selectable Wi-Fi connection profiles.
- Removed installation-specific Wi-Fi network names.
- Added /etc/wifi.env to the systemd service.

#### Witty Pi MQTT 1.6.4

- Externalized MQTT authentication credentials.
- Made MQTT broker and port configurable.
- Preserved existing hardware control and telemetry logic.

#### Cloudflare

- Replaced installation-specific hostnames with example domains.
- Preserved local MQTT proxy ports.

### Security

- Excluded private credential files.
- Documented disabled TLS certificate verification.
- Documented privileged MQTT commands and access restrictions.

### Validation

- Python and Bash syntax checks passed before version updates.
- Configuration changes reviewed against the original export.
- Runtime validation pending.
- Complete security audit pending.
