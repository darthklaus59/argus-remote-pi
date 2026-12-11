# ARGUS Troubleshooting Guide

## 1. Diagnostic Strategy

Always investigate connectivity problems in the
following order:

1. Power supply and system availability.
2. Wireless connection.
3. IP address and routing.
4. DNS resolution.
5. Vodafone captive-portal authentication.
6. Cloudflare tunnel connectivity.
7. MQTT proxy connectivity.
8. Application services.
9. Home Assistant integration.

Avoid changing multiple configuration parameters
simultaneously.

Collect logs before restarting services.

## 2. Independent Maintenance Access

The dedicated Ethernet maintenance connection
provides access even when wireless connectivity
or internet access is unavailable.

Reference configuration:

| Device | IP address |
|--------|------------|
| ARGUS | 192.168.50.1/24 |
| Maintenance computer | 192.168.50.2/24 |

No default gateway is required on this connection.

Connect directly using SSH:

    ssh root@192.168.50.1

Root SSH access must be explicitly permitted on
the target system. Otherwise, use an authorized
maintenance account.

See [Maintenance Network](../maintenance/network/README.md).

## 3. System Overview

Check system availability and resources:

    uptime
    free -h
    df -h
    systemctl --failed

Inspect recent system warnings:

    journalctl -b -p warning --no-pager

## 4. Wireless Connectivity

Inspect NetworkManager status:

    nmcli device status
    nmcli connection show --active
    nmcli device wifi list

Inspect the wireless interface:

    ip address show wlan0
    iw dev wlan0 link

Inspect routing:

    ip route
    ip -6 route

Review NetworkManager logs:

    journalctl -u NetworkManager -n 100 --no-pager

### Weak Wireless Signal

Public hotspot signal strength may fluctuate.

Temporary disconnections and failed authentication
attempts were observed during reference testing.

Allow sufficient time for the wireless connection
to stabilize before attempting authentication.

A successful wireless association does not
necessarily indicate working internet access.

## 5. Vodafone Captive Portal

Check the authentication service:

    systemctl status vdf-login.service

Inspect recent authentication logs:

    journalctl -u vdf-login.service -n 100 --no-pager

Follow live authentication logs:

    journalctl -u vdf-login.service -f

Inspect the application log:

    tail -n 100 /var/log/vdf-login.log

### Internet Connectivity Test

Test IPv4 connectivity:

    curl -4 -I --max-time 15 http://neverssl.com/

Test IPv6 separately:

    curl -6 -I --max-time 15 http://neverssl.com/

A captive-portal redirect may indicate that
authentication is required.

Inspect DNS resolution:

    getent ahosts hotspot.vodafone.de

Successful DNS resolution alone does not confirm
working internet connectivity.

### Known Observations

The following conditions were observed during
reference testing:

- Intermittent hotspot availability.
- Wireless association without internet access.
- IPv4 connection timeouts.
- Unavailable IPv6 routing.
- Multiple authentication attempts required.
- Authentication not always triggered after
  switching from home Wi-Fi to a Vodafone network.

These observations do not necessarily share
a single root cause.

### Manual Authentication Recovery

After collecting diagnostic information:

    systemctl restart vdf-login.service

A successful oneshot service may appear as
inactive (dead) after completion.

This is not necessarily a failure.

Inspect the service exit status and logs.

## 6. Vodafone Authentication Timer

Check the optional timer:

    systemctl status vdf-login.timer
    systemctl list-timers --all vdf-login.timer

The reference timer runs approximately two minutes
after boot and subsequently at ten-minute intervals.

Periodic authentication was investigated during
connectivity stability testing.

A causal relationship between timer execution
and wireless disconnections was not established.

Compare behavior with and without the timer
under otherwise equivalent conditions.

Temporarily stop the timer:

    systemctl stop vdf-login.timer

Restore timer operation after testing:

    systemctl start vdf-login.timer

These commands change runtime state but do not
change the timer's persistent enablement.

## 7. Cloudflare Connectivity

Check the three Cloudflare services:

    systemctl status cloudflared.service
    systemctl status cloudflared-mqtt.service
    systemctl status cloudflared-mqtts.service

Inspect listening ports:

    ss -lntp | grep cloudflared

Expected local endpoints:

| Address | Purpose |
|---------|---------|
| 127.0.0.1:20241 | Tunnel readiness |
| 127.0.0.1:18830 | MQTT TLS proxy |
| 127.0.0.1:18831 | MQTT TCP proxy |

Check tunnel readiness:

    curl -fsS --max-time 5 http://127.0.0.1:20241/ready

Inspect tunnel logs:

    journalctl -u cloudflared.service -n 100 --no-pager

Inspect MQTT proxy logs:

    journalctl -u cloudflared-mqtt.service -n 100 --no-pager

    journalctl -u cloudflared-mqtts.service -n 100 --no-pager

A listening local proxy port does not prove that
the remote MQTT broker is reachable.

Tunnel readiness does not confirm the availability
of every remote service.

## 8. MQTT Application Services

Check application status:

    systemctl status wifi_rssi_mqtt.service
    systemctl status wittypi-mqtt.service
    systemctl status zigbee2mqtt.service

Inspect application logs:

    journalctl -u wifi_rssi_mqtt.service -n 100 --no-pager

    journalctl -u wittypi-mqtt.service -n 100 --no-pager

    journalctl -u zigbee2mqtt.service -n 100 --no-pager

### Missing MQTT Environment Variables

A typical Python error is:

    KeyError: 'MQTT_USERNAME'

Verify the environment file configuration:

    systemctl show wifi_rssi_mqtt.service -p EnvironmentFiles

    systemctl show wittypi-mqtt.service -p EnvironmentFiles

    systemctl show zigbee2mqtt.service -p EnvironmentFiles

Check file existence and permissions:

    ls -l /etc/mqtt.env /etc/wifi.env

Check whether the required variable names exist
without displaying their values:

    grep -E '^MQTT_(BROKER|PORT|USERNAME|PASSWORD)=' /etc/mqtt.env | cut -d= -f1

The Python applications require MQTT_USERNAME
and MQTT_PASSWORD in their process environment.

Do not publish environment file contents.

After correcting a systemd unit definition:

    systemctl daemon-reload

Restart only the affected service after verifying
that the hardware and operating conditions permit it.

## 9. Python Dependencies

Reference environment:

| Component | Version |
|-----------|---------|
| Python | 3.13.5 |
| Paho MQTT | 2.1.0 |
| GPIOZero | 2.0.1 |
| lgpio | 0.2.2.0 |

Verify imports using the same interpreter as
the systemd services:

    /usr/bin/python3 -c "import paho.mqtt.client"
    /usr/bin/python3 -c "import gpiozero"
    /usr/bin/python3 -c "import lgpio"

Prefer distribution-provided Python packages.

See [Installation Components](../install/README.md).

## 10. Witty Pi Integration

Check vendor service availability:

    systemctl status wittypi.service

Check the ARGUS extension:

    systemctl status wittypi-mqtt.service

Verify the vendor installation directory:

    ls -ld /opt/wittypi

Check system time:

    timedatectl

Review telemetry and hardware-related errors:

    journalctl -u wittypi-mqtt.service -n 100 --no-pager

Do not change GPIO assignments, battery thresholds
or alarm parameters without verifying the connected
hardware.

Battery state-of-charge estimation is not a
substitute for independent battery protection.

## 11. UUGear Web Interface

If the web interface loads but the WebSocket
connection fails, inspect the browser developer
console.

A known configuration issue occurs when the server
bind address 0.0.0.0 is also used as the browser's
WebSocket destination.

See:

[Dynamic WebSocket Host Fix](../power-management/wittypi/uwi/UWI-WEBSOCKET-FIX.md)

For remote HTTPS access, also verify WebSocket
protocol compatibility and Cloudflare Access policies.

## 12. Zigbee2MQTT

Check the coordinator device:

    ls -l /dev/serial/by-id/

Check the service:

    systemctl status zigbee2mqtt.service

Inspect logs:

    journalctl -u zigbee2mqtt.service -n 100 --no-pager

Check the frontend listener:

    ss -lntp | grep ':8080'

Verify:

- Coordinator device path.
- Coordinator adapter type.
- MQTT proxy availability.
- MQTT credentials.
- Existing Zigbee network parameters.

Do not regenerate Zigbee network parameters
as a routine troubleshooting measure.

See [Zigbee2MQTT Integration](../zigbee/README.md).

## 13. Home Assistant Integration

Verify MQTT broker connectivity and discovery.

Reference topic namespaces:

    argus/#
    homeassistant/#

Check whether application telemetry is reaching
the broker before investigating dashboard or
entity configuration problems.

Review MQTT access permissions and topic conflicts.

Avoid publishing test commands to operational
hardware control topics.

## 14. Long-Term Stability Testing

Monitor the system over an extended period
without unnecessary configuration changes.

Record:

- Wireless signal strength.
- Network connection changes.
- Authentication attempts.
- Cloudflare tunnel availability.
- MQTT connection interruptions.
- Application service restarts.
- Battery voltage.
- System uptime.

Change only one relevant parameter at a time
when investigating intermittent failures.

Distinguish between observed symptoms,
confirmed causes and unverified assumptions.

## 15. Diagnostic Data and Security

Before sharing diagnostic output, remove:

- MQTT credentials.
- Vodafone credentials.
- Cloudflare tunnel credentials.
- Private hostnames.
- Zigbee network keys.
- Authentication tokens.
- Sensitive device identifiers.

See [Security Considerations](SECURITY.md).

## 16. Validation Status

This guide is based on the ARGUS reference
installation and previous troubleshooting experience.

Not every diagnostic procedure has been independently
validated on a clean installation.
