# ARGUS Remote Pi – Roadmap

## Vision

ARGUS aims to become a modular, autonomous Raspberry Pi IoT gateway for remote and off-grid locations. Originally developed for a remote garage, the architecture is intended to support a wide range of installations without requiring a dedicated fixed-line internet connection or a publicly reachable IP address.

The central idea is to separate connectivity, power management, local control and home automation integration. Each layer should be independently adaptable to the requirements of a particular installation.

## 1. Current foundation

The existing project provides the following building blocks:

- Automatic Vodafone Hotspot and Homespot authentication.
- Standard Wi-Fi connectivity and independent Ethernet maintenance access.
- Cloudflare tunnels and MQTT connectivity.
- Home Assistant integration through MQTT and MQTT Discovery.
- Zigbee2MQTT integration for wireless sensors and actuators.
- Witty Pi power management and LiFePO4 battery monitoring.
- Local lighting and alarm control.
- Remote system monitoring and maintenance.
- Installation tools, technical documentation and initial regression tests.

The project is based on a real-world installation. The public installation tools still require full deployment testing, and comprehensive hardware and security validation remains outstanding.

## 2. Primary development goal: LTE and 5G connectivity

**Adding native cellular connectivity, with explicit support for 5G and LTE fallback, is a primary development goal for ARGUS.**

A compatible USB modem, cellular HAT or external cellular router would allow ARGUS to operate independently of public Wi-Fi hotspots. With a suitable SIM, data plan, antenna and network coverage, the gateway could be deployed almost anywhere within cellular network reach.

The goal is to integrate cellular connectivity without requiring substantial changes to the existing MQTT, Zigbee, power management or local control components.

### Planned capabilities

- Support for compatible 5G and LTE modems on Raspberry Pi Linux.
- SIM and APN configuration, with secure handling of credentials.
- Integration with NetworkManager and, where appropriate, ModemManager.
- Cellular signal strength, network registration and connection status reported through MQTT.
- Automatic reconnection after temporary network outages.
- Configurable network priorities and failover between Wi-Fi, Ethernet and cellular connections.
- Automatic recovery of Cloudflare and MQTT connectivity after network changes.
- Monitoring of cellular data usage and modem power consumption where supported.
- Support for external antennas where required by the installation.

### Engineering and validation

Modem selection must consider Linux driver support, antenna requirements, regional frequency bands, peak current consumption, thermal management and reliable operation on battery power. LTE fallback is desirable where 5G coverage is unavailable or where LTE provides a better energy or cost profile.

Cellular integration is planned, not yet implemented or validated. No particular modem model has been selected.

## 3. Connectivity-independent architecture

```text
                  INTERNET ACCESS
        +----------------------------------+
        | Standard Wi-Fi        [Existing] |
        | Vodafone Hotspot      [Existing] |
        | Vodafone Homespot     [Existing] |
        | Ethernet uplink       [Optional] |
        | LTE / 5G modem        [Planned]  |
        | Satellite connection  [Future]   |
        +----------------+-----------------+
                         |
              Network connectivity layer
                         |
        +----------------+-----------------+
        |           ARGUS CORE             |
        |           Raspberry Pi           |
        |                                  |
        | MQTT / Cloudflare connectivity   |<----> Remote Home Assistant
        | Zigbee2MQTT                      |
        | Local lighting and alarm logic   |
        | System health and maintenance    |
        | Witty Pi / battery monitoring    |
        +----------------+-----------------+
                         |
             Local sensors and actuators
```

The diagram represents the target architecture. Ethernet maintenance access already exists; Ethernet as an internet uplink and automatic multi-network failover require configuration and validation.

## 4. Real-world use cases

| Location | Potential applications |
| --- | --- |
| Remote garages | Lighting, intrusion detection, battery monitoring and remote maintenance |
| Caravans and motorhomes | Temperature, battery state, door sensors and remote monitoring |
| Garden sheds and allotments | Environmental sensors, lighting and energy monitoring |
| Holiday homes and cabins | Temperature, humidity, water-leak detection and remote control |
| Apiaries | Environmental monitoring and remote sensor collection |
| Agricultural installations | Distributed sensors and remote equipment monitoring |
| Solar-powered stations | Battery telemetry, energy management and autonomous operation |
| Remote technical facilities | Equipment status, diagnostics and remote maintenance |

Combining cellular connectivity with a suitable solar charging system and battery supply could make ARGUS particularly useful at locations without mains electricity or fixed-line internet. Actual autonomy depends on the energy budget, solar yield, battery capacity, network coverage and operating schedule.

## 5. Home Assistant and MQTT strategy

MQTT remains the preferred communication foundation for ARGUS. It provides a lightweight, platform-independent interface between remote installations and a central home automation system.

Home Assistant is a particularly suitable integration target: MQTT Discovery can expose remote sensors, switches and diagnostic entities without requiring Home Assistant itself to run at every remote location. Multiple ARGUS installations could eventually be managed from one central Home Assistant instance.

### Planned improvements

- Configurable MQTT topic prefixes and unique device identifiers for multiple ARGUS gateways.
- Improved Home Assistant Discovery coverage and consistent availability reporting.
- Better recovery after interrupted connections.
- Optional local buffering of selected telemetry during internet outages, with defined limits and replay behaviour.
- Clear separation between local control functions and remote commands.
- Stronger MQTT authentication, topic-level access controls and TLS certificate verification.

MQTT should remain the stable, documented interface. A dedicated Home Assistant integration, REST API or other interfaces may be evaluated later if they provide a clear benefit. These are optional extensions rather than replacements for MQTT or requirements for operating ARGUS.

## 6. Additional development opportunities

| Feature | Status | Objective |
| --- | --- | --- |
| LTE / 5G connectivity | Primary goal | Independent cellular internet access |
| Automatic network failover | Planned | Reliable switching between available uplinks |
| Multi-instance support | Planned | Multiple remote gateways in one Home Assistant installation |
| Solar charge controller integration | Future option | Energy generation and charging telemetry |
| GNSS / GPS | Future option | Location reporting for mobile installations |
| LoRa / LoRaWAN | Future option | Long-range, low-power sensor connectivity |
| Local telemetry buffering | Future option | Improved resilience during internet outages |
| WireGuard connectivity | Future option | Alternative remote access architecture |
| Satellite internet | Future option | Connectivity beyond terrestrial network coverage |

## 7. Reliability, security and deployment

Before declaring a stable public release, development should prioritize:

- Clean-system installation tests and safe handling of existing configurations.
- Hardware validation and extended runtime tests.
- Network outage, failover and reconnection tests.
- Battery runtime and cellular power consumption measurements.
- Review of TLS verification, credentials, privileged services and remote command permissions.
- Validation of local alarm behaviour during network and power failures.

ARGUS is not a certified fire, intrusion or life-safety system. Remote connectivity must not be treated as a guarantee of alarm delivery or availability.

## 8. Development priorities

1. Validate the existing public installation and improve security and reliability.
2. Select and evaluate suitable LTE / 5G hardware.
3. Implement cellular connectivity and automatic network recovery.
4. Extend MQTT telemetry and Home Assistant Discovery for cellular operation.
5. Introduce configurable multi-instance support.
6. Evaluate solar integration and additional connectivity options.

These priorities describe development goals, not fixed release dates or guarantees of implementation.

## 9. Community contributions

Feedback, hardware recommendations, modem compatibility reports, installation experiences and contributions are welcome. In particular, real-world experience with cellular connectivity, low-power Raspberry Pi installations, solar-powered systems and Home Assistant integration would help extend ARGUS beyond its original use case.

## Long-term objective

**One modular gateway architecture, many different locations and applications.**

ARGUS should make remote IoT installations accessible, maintainable and adaptable, whether connected through public Wi-Fi, a local router, Ethernet or a future LTE / 5G connection. MQTT and Home Assistant provide a common foundation for bringing these distributed installations together.

---

[Back to the project README](../README.md)
