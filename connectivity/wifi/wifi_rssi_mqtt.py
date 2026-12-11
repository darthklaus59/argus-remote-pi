#!/usr/bin/env python3

# ==============================================================================
#
# Script Name: wifi_rssi_mqtt_v6.py
# Version: V6.2.4
# Date: 2026-11-20
#
# Description:
# Scans configured Wi-Fi networks using nmcli, reads system CPU temperature
# and system uptime, and publishes the metrics via MQTT.
#
# Home Assistant MQTT Discovery is published once after the MQTT connection.
# Sensor values are then published every POLL_INTERVAL seconds, and Wi-Fi
# telemetry is refreshed immediately after manual WLAN selection or refresh button.
#
# MQTT currently uses the Cloudflared local TCP proxy on port 18830.
# This is plain MQTT with TLS.
#
# ==============================================================================

import ssl
import os
import json
import subprocess
import time
import socket
import re
import threading
import paho.mqtt.client as mqtt


# ==============================================================================
# Script & MQTT configuration
# ==============================================================================

VERSION = "6.2.4"

MQTT_BROKER = os.environ.get("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "18830"))

# Load MQTT credentials from environment
MQTT_USERNAME = os.environ["MQTT_USERNAME"]
MQTT_PASSWORD = os.environ["MQTT_PASSWORD"]

MQTT_TOPIC_PREFIX = "argus"

POLL_INTERVAL = 60

# MQTT heartbeat
HEARTBEAT_INTERVAL = 30
STATUS_TOPIC = f"{MQTT_TOPIC_PREFIX}/status"
LAST_SEEN_TOPIC = f"{MQTT_TOPIC_PREFIX}/last_seen"

# Network diagnostics & manual Wi-Fi select
ACTIVE_WIFI_TOPIC = f"{MQTT_TOPIC_PREFIX}/wifi/active"
WIFI_RSSI_TOPIC = f"{MQTT_TOPIC_PREFIX}/wifi/rssi"
IP_ADDRESS_TOPIC = f"{MQTT_TOPIC_PREFIX}/wifi/ip"
VISIBLE_NETWORKS_TOPIC = f"{MQTT_TOPIC_PREFIX}/wifi/networks"
WIFI_SELECT_STATE_TOPIC = f"{MQTT_TOPIC_PREFIX}/wifi/select_state"


# ==============================================================================
# Home Assistant MQTT Discovery
# ==============================================================================

HA_DISCOVERY_PREFIX = "homeassistant"

DEVICE_IDENTIFIER = "argus_raspberry_pi"

DEVICE_INFO = {
    "identifiers": [DEVICE_IDENTIFIER],
    "name": "Argus Raspberry Pi",
    "manufacturer": "unimatrix",
    "model": "Raspberry Pi3+",
}


# ==============================================================================
# Target SSIDs or substrings to match (case-insensitive)
# ==============================================================================

TARGET_SSIDS = [
    ssid.strip().lower()
    for ssid in os.environ.get(
        "WIFI_TARGET_SSIDS",
        "vodafone homespot,vodafone hotspot",
    ).split(",")
    if ssid.strip()
]

# Manual Wi-Fi selection & commands from Home Assistant.
# Wi-Fi networks are NOT selected automatically.
WIFI_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/wifi"
REBOOT_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/reboot"
REFRESH_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/refresh"

WIFI_NETWORKS = [
    name.strip()
    for name in os.environ.get(
        "WIFI_NETWORKS",
        "Vodafone Hotspot,Vodafone Homespot",
    ).split(",")
    if name.strip()
]

WIFI_CONNECTION_TIMEOUT = 20
WIFI_ACTIVE_WAIT_TIMEOUT = 8
WIFI_RESTORE_WAIT_TIMEOUT = 6

# Serialize manual Wi-Fi switches and prevent overlapping telemetry publishes
wifi_action_lock = threading.Lock()
publish_lock = threading.Lock()


# ==============================================================================
# Manual Wi-Fi control & refresh
# ==============================================================================

def publish_wifi_select_state(client, active_wifi):
    """Publish current Wi-Fi selection state if it matches a configured option."""
    if active_wifi in WIFI_NETWORKS:
        try:
            client.publish(WIFI_SELECT_STATE_TOPIC, active_wifi, qos=0, retain=True)
        except Exception as e:
            print("Error publishing WiFi select state:", e)


def get_current_wifi_connection():
    """Return the currently active Wi-Fi connection."""
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "ACTIVE,NAME,TYPE", "connection", "show"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )

        for line in result.stdout.splitlines():
            parts = line.split(":", 2)

            if len(parts) == 3 and parts[0] == "yes":
                if parts[2] == "802-11-wireless":
                    return parts[1]

    except Exception as e:
        print("Error reading current WiFi connection:", e)

    return None


def _wait_for_wifi_connection(expected_name, timeout_sec=8):
    """Poll NetworkManager until expected_name becomes active or timeout expires."""
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        current = get_current_wifi_connection()
        if current == expected_name:
            return current
        time.sleep(1)
    return get_current_wifi_connection()


def _wait_for_mqtt_connected(client, timeout_sec=5):
    """Wait briefly if a network switch caused a momentary MQTT reconnect."""
    deadline = time.monotonic() + timeout_sec
    while not client.is_connected() and time.monotonic() < deadline:
        time.sleep(0.5)
    return client.is_connected()


def refresh_and_publish_all(client):
    """Scan Wi-Fi, CPU temp, and uptime immediately and publish all metrics to MQTT."""
    _wait_for_mqtt_connected(client, timeout_sec=5)

    wifi_data = get_wifi_data()
    cpu_temp = get_cpu_temp()
    uptime = get_uptime()
    active_wifi = get_current_wifi_connection()
    active_rssi = get_active_wifi_rssi()
    ip_address = get_ip_address()

    publish_values(
        client,
        wifi_data=wifi_data,
        cpu_temp=cpu_temp,
        uptime=uptime,
        active_wifi=active_wifi,
        active_rssi=active_rssi,
        ip_address=ip_address,
        update_select_state=True,
    )
    publish_heartbeat(client)

    print(
        "Refreshed ->",
        active_wifi,
        active_rssi,
        ip_address,
        cpu_temp,
    )


def connect_wifi_manually(network_name, client=None):
    """
    Manually switch to the WLAN selected from Home Assistant.

    Only reverts the select state after failed connection attempts (and optional
    restore of the previous connection), then refreshes all Wi-Fi metrics.
    """
    if network_name not in WIFI_NETWORKS:
        print(f"Rejected unknown WiFi network: {network_name}")
        if client is not None:
            publish_wifi_select_state(client, get_current_wifi_connection())
        return False

    with wifi_action_lock:
        previous_connection = get_current_wifi_connection()

        print(f"Manual WiFi selection: {network_name}")
        print(f"Previous WiFi connection: {previous_connection}")

        switched = False
        try:
            result = subprocess.run(
                ["nmcli", "connection", "up", "id", network_name],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=WIFI_CONNECTION_TIMEOUT,
                check=False,
            )

            if result.returncode == 0:
                current_connection = _wait_for_wifi_connection(
                    network_name, timeout_sec=WIFI_ACTIVE_WAIT_TIMEOUT
                )
                if current_connection == network_name:
                    print(f"WiFi successfully connected: {network_name}")
                    switched = True
                else:
                    print(
                        "nmcli returned success, but requested WiFi "
                        f"did not become active in time. Active: {current_connection}"
                    )
            else:
                print(f"WiFi connection failed: {network_name}")
                if result.stderr.strip():
                    print(result.stderr.strip())

        except subprocess.TimeoutExpired:
            print(f"WiFi connection timeout: {network_name}")

        except Exception as e:
            print(f"WiFi connection error: {network_name}:", e)

        # Restore previous connection only after the requested connection failed
        if not switched and previous_connection and previous_connection != network_name:
            print(f"Connection attempt failed. Restoring previous WiFi: {previous_connection}")
            try:
                restore = subprocess.run(
                    ["nmcli", "connection", "up", "id", previous_connection],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=WIFI_CONNECTION_TIMEOUT,
                    check=False,
                )
                if restore.returncode == 0:
                    _wait_for_wifi_connection(
                        previous_connection, timeout_sec=WIFI_RESTORE_WAIT_TIMEOUT
                    )
                    print(f"Previous WiFi connection restored: {previous_connection}")
                else:
                    print(
                        "Could not restore previous WiFi connection:",
                        restore.stderr.strip(),
                    )
            except Exception as e:
                print("Error restoring previous WiFi connection:", e)

        if client is not None:
            # Brief settle delay so DHCP/IP and RSSI reflect the final link state
            time.sleep(1)
            refresh_and_publish_all(client)

        return switched


# ==============================================================================
# Diagnostic helpers
# ==============================================================================

def get_active_wifi_rssi():
    """Return the signal percentage of the active Wi-Fi connection."""
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "ACTIVE,SIGNAL", "device", "wifi"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )

        for line in result.stdout.splitlines():
            if line.startswith("yes:") or line.startswith("ja:"):
                value = line.split(":", 1)[1].strip()
                return int(value) if value else None

    except Exception as e:
        print("Error reading active WiFi RSSI:", e)

    return None


def get_ip_address():
    """Return the local IP address used for the default route."""
    try:
        result = subprocess.run(
            ["ip", "route", "get", "1.1.1.1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )

        match = re.search(r"\bsrc\s+(\S+)", result.stdout)
        if match:
            return match.group(1)

    except Exception as e:
        print("Error reading IP address:", e)

    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return None


def get_visible_networks(wifi_data):
    """Return one entry per visible SSID, keeping the strongest signal."""
    networks = {}

    for entry in wifi_data:
        ssid = entry["ssid"]
        if ssid not in networks or entry["rssi"] > networks[ssid]["rssi"]:
            networks[ssid] = {
                "ssid": ssid,
                "rssi": entry["rssi"],
                "channel": entry["channel"],
            }

    return sorted(
        networks.values(),
        key=lambda item: item["rssi"],
        reverse=True,
    )


def publish_heartbeat(client):
    """Publish online status and the timestamp of the last heartbeat."""
    try:
        last_seen = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        client.publish(STATUS_TOPIC, "online", qos=1, retain=True)
        client.publish(LAST_SEEN_TOPIC, last_seen, qos=1, retain=True)
    except Exception as e:
        print("Error publishing heartbeat:", e)


# ==============================================================================
# MQTT callbacks & command handling
# ==============================================================================

def on_connect(client, userdata, flags, reason_code, properties=None):
    """Re-subscribe to command topics and immediately restore 'online' state on every (re)connect."""
    print(f"MQTT connected (reason_code={reason_code}). Subscribing to command topics...")
    client.subscribe(WIFI_COMMAND_TOPIC, qos=0)
    client.subscribe(REBOOT_COMMAND_TOPIC, qos=0)
    client.subscribe(REFRESH_COMMAND_TOPIC, qos=0)
    publish_heartbeat(client)


def on_message(client, userdata, msg):
    payload = msg.payload.decode("utf-8", errors="ignore").strip()
    print("MQTT command:", msg.topic, payload)

    # Manual WiFi selection
    if msg.topic == WIFI_COMMAND_TOPIC:
        connect_wifi_manually(payload, client=client)
        return

    # Manual refresh button
    if msg.topic == REFRESH_COMMAND_TOPIC and payload.upper() == "PRESS":
        print("Manual refresh command received.")
        refresh_and_publish_all(client)
        return

    # Reboot
    if msg.topic == REBOOT_COMMAND_TOPIC and payload.upper() == "PRESS":
        print("Reboot command received.")
        time.sleep(1)
        try:
            subprocess.Popen(["sudo", "/sbin/reboot"])
        except Exception as e:
            print("Error executing reboot:", e)


# ==============================================================================
# Run nmcli and parse output
# ==============================================================================

def get_wifi_data():
    try:
        result = subprocess.run(
            ["nmcli", "-f", "SSID,BSSID,SIGNAL,CHAN", "device", "wifi"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )

        lines = result.stdout.strip().split("\n")[1:]
        wifi_data = []

        for line in lines:
            parts = line.strip().split()
            if len(parts) >= 4:
                ssid = " ".join(parts[:-3])
                bssid = parts[-3]
                signal = parts[-2]
                chan = parts[-1]

                ssid_lower = ssid.lower()
                if any(target.lower() in ssid_lower for target in TARGET_SSIDS):
                    try:
                        rssi = int(signal)
                    except ValueError:
                        continue

                    wifi_data.append(
                        {
                            "ssid": ssid,
                            "bssid": bssid.lower().replace(":", ""),
                            "rssi": rssi,
                            "channel": chan,
                        }
                    )

        return wifi_data

    except subprocess.CalledProcessError as e:
        print("Error running nmcli:", e.stderr)
        return []


# ==============================================================================
# Read CPU temperature & system uptime
# ==============================================================================

def get_cpu_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            temp = float(f.read().strip()) / 1000.0
        return round(temp, 1)
    except Exception as e:
        print("Error reading CPU temperature:", e)
        return None


def get_uptime():
    try:
        result = subprocess.run(
            ["uptime"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except Exception as e:
        print("Error reading system uptime:", e)
        return None


# ==============================================================================
# Create and publish Home Assistant MQTT Discovery
# ==============================================================================

def publish_discovery(client, wifi_data):
    print("Publishing Home Assistant MQTT Discovery...")

    # Script Version Sensor
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_script_version/config",
        json.dumps({
            "name": "Script Version",
            "unique_id": "argus_script_version",
            "state_topic": f"{MQTT_TOPIC_PREFIX}/version",
            "icon": "mdi:script-text-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # CPU temperature
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_cpu_temperature/config",
        json.dumps({
            "name": "CPU Temperature",
            "unique_id": "argus_cpu_temperature",
            "state_topic": f"{MQTT_TOPIC_PREFIX}/cpu_temperature",
            "device_class": "temperature",
            "state_class": "measurement",
            "unit_of_measurement": "°C",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Uptime
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_uptime/config",
        json.dumps({
            "name": "Uptime",
            "unique_id": "argus_uptime",
            "state_topic": f"{MQTT_TOPIC_PREFIX}/uptime",
            "icon": "mdi:clock-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Wi-Fi sensors
    for entry in wifi_data:
        clean_ssid = (
            entry["ssid"]
            .lower()
            .replace("-", "_")
            .replace(" ", "_")
            .replace("!", "")
        )
        bssid = entry["bssid"]

        unique_id_rssi = f"argus_wifi_{clean_ssid}_{bssid}_rssi"
        client.publish(
            f"{HA_DISCOVERY_PREFIX}/sensor/{unique_id_rssi}/config",
            json.dumps({
                "name": f"{entry['ssid']} RSSI",
                "unique_id": unique_id_rssi,
                "state_topic": f"{MQTT_TOPIC_PREFIX}/{clean_ssid}/{bssid}/rssi",
                "state_class": "measurement",
                "unit_of_measurement": "%",
                "icon": "mdi:wifi",
                "device": DEVICE_INFO,
            }),
            qos=0,
            retain=True,
        )

        unique_id_channel = f"argus_wifi_{clean_ssid}_{bssid}_channel"
        client.publish(
            f"{HA_DISCOVERY_PREFIX}/sensor/{unique_id_channel}/config",
            json.dumps({
                "name": f"{entry['ssid']} Channel",
                "unique_id": unique_id_channel,
                "state_topic": f"{MQTT_TOPIC_PREFIX}/{clean_ssid}/{bssid}/channel",
                "icon": "mdi:wifi",
                "device": DEVICE_INFO,
            }),
            qos=0,
            retain=True,
        )

    # Manual Wi-Fi selection dropdown
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/select/argus_raspberry_pi_wifi_select/config",
        json.dumps({
            "name": "WiFi Select",
            "unique_id": "argus_raspberry_pi_wifi_select",
            "state_topic": WIFI_SELECT_STATE_TOPIC,
            "command_topic": WIFI_COMMAND_TOPIC,
            "options": WIFI_NETWORKS,
            "icon": "mdi:wifi-cog",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Online / offline status
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_status/config",
        json.dumps({
            "name": "Argus Online",
            "unique_id": "argus_status",
            "state_topic": STATUS_TOPIC,
            "payload_on": "online",
            "payload_off": "offline",
            "device_class": "connectivity",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Last Seen
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_last_seen/config",
        json.dumps({
            "name": "Last Seen",
            "unique_id": "argus_last_seen",
            "state_topic": LAST_SEEN_TOPIC,
            "icon": "mdi:clock-check-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Active Wi-Fi
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_wifi_active/config",
        json.dumps({
            "name": "Active Wi-Fi",
            "unique_id": "argus_wifi_active",
            "state_topic": ACTIVE_WIFI_TOPIC,
            "icon": "mdi:wifi-check",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Active Wi-Fi RSSI
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_wifi_active_rssi/config",
        json.dumps({
            "name": "Active Wi-Fi RSSI",
            "unique_id": "argus_wifi_active_rssi",
            "state_topic": WIFI_RSSI_TOPIC,
            "state_class": "measurement",
            "unit_of_measurement": "%",
            "icon": "mdi:wifi-strength-2",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # IP address
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_ip_address/config",
        json.dumps({
            "name": "IP Address",
            "unique_id": "argus_ip_address",
            "state_topic": IP_ADDRESS_TOPIC,
            "icon": "mdi:ip-network",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Visible Wi-Fi networks
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/sensor/argus_wifi_networks/config",
        json.dumps({
            "name": "Visible Wi-Fi Networks",
            "unique_id": "argus_wifi_networks",
            "state_topic": VISIBLE_NETWORKS_TOPIC,
            "icon": "mdi:wifi-strength-4",
            "device": DEVICE_INFO,
        }, ensure_ascii=False),
        qos=0,
        retain=True,
    )

    # Refresh button
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/button/argus_raspberry_pi_refresh/config",
        json.dumps({
            "name": "Refresh Values",
            "unique_id": "argus_raspberry_pi_refresh",
            "command_topic": REFRESH_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:refresh",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    # Reboot button
    client.publish(
        f"{HA_DISCOVERY_PREFIX}/button/argus_raspberry_pi_reboot/config",
        json.dumps({
            "name": "Reboot",
            "unique_id": "argus_raspberry_pi_reboot",
            "command_topic": REBOOT_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:restart",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }),
        qos=0,
        retain=True,
    )

    print("Home Assistant MQTT Discovery published.")


# ==============================================================================
# Publish current sensor values
# ==============================================================================

def publish_values(
    client,
    wifi_data,
    cpu_temp,
    uptime,
    active_wifi,
    active_rssi,
    ip_address,
    update_select_state=True,
):
    with publish_lock:
        if wifi_data:
            for entry in wifi_data:
                clean_ssid = (
                    entry["ssid"]
                    .lower()
                    .replace("-", "_")
                    .replace(" ", "_")
                    .replace("!", "")
                )
                topic_base = f"{MQTT_TOPIC_PREFIX}/{clean_ssid}/{entry['bssid']}"

                client.publish(f"{topic_base}/rssi", entry["rssi"], qos=0, retain=True)
                client.publish(f"{topic_base}/channel", entry["channel"], qos=0, retain=True)

        if cpu_temp is not None:
            client.publish(f"{MQTT_TOPIC_PREFIX}/cpu_temperature", cpu_temp, qos=0, retain=True)

        if uptime is not None:
            client.publish(f"{MQTT_TOPIC_PREFIX}/uptime", uptime, qos=0, retain=True)

        if active_wifi is not None:
            client.publish(ACTIVE_WIFI_TOPIC, active_wifi, qos=0, retain=True)
            if update_select_state:
                publish_wifi_select_state(client, active_wifi)

        if active_rssi is not None:
            client.publish(WIFI_RSSI_TOPIC, active_rssi, qos=0, retain=True)

        if ip_address is not None:
            client.publish(IP_ADDRESS_TOPIC, ip_address, qos=0, retain=True)

        if wifi_data is not None:
            client.publish(
                VISIBLE_NETWORKS_TOPIC,
                json.dumps(get_visible_networks(wifi_data), ensure_ascii=False),
                qos=0,
                retain=True,
            )


# ==============================================================================
# Main
# ==============================================================================

def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

    # Enable SSL/TLS and ignore local certificate warnings for IP usage
    client.tls_set(cert_reqs=ssl.CERT_NONE)
    client.tls_insecure_set(True)

    # Last Will: HA gets "offline" if MQTT disappears unexpectedly.
    client.will_set(STATUS_TOPIC, "offline", qos=1, retain=True)

    client.on_connect = on_connect
    client.on_message = on_message

    print(f"Connecting to MQTT {MQTT_BROKER}:{MQTT_PORT}...")
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    client.loop_start()

    # Initial scan
    wifi_data = get_wifi_data()
    cpu_temp = get_cpu_temp()
    uptime = get_uptime()
    active_wifi = get_current_wifi_connection()
    active_rssi = get_active_wifi_rssi()
    ip_address = get_ip_address()

    # Home Assistant Discovery
    publish_discovery(client, wifi_data)

    # Publish Script Version (Retained)
    client.publish(f"{MQTT_TOPIC_PREFIX}/version", VERSION, qos=0, retain=True)

    # Publish initial values & heartbeat
    publish_values(
        client,
        wifi_data,
        cpu_temp,
        uptime,
        active_wifi,
        active_rssi,
        ip_address,
        update_select_state=True,
    )
    publish_heartbeat(client)
    print("Initial values published.")

    last_poll = time.monotonic()
    last_heartbeat = time.monotonic()

    # Main update loop (checks heartbeat every 30s and full metrics every 60s)
    while True:
        time.sleep(5)
        now = time.monotonic()

        if now - last_heartbeat >= HEARTBEAT_INTERVAL:
            publish_heartbeat(client)
            last_heartbeat = now

        if now - last_poll >= POLL_INTERVAL:
            wifi_data = get_wifi_data()
            cpu_temp = get_cpu_temp()
            uptime = get_uptime()
            active_wifi = get_current_wifi_connection()
            active_rssi = get_active_wifi_rssi()
            ip_address = get_ip_address()

            if (
                wifi_data
                or cpu_temp is not None
                or uptime is not None
                or active_wifi is not None
                or ip_address is not None
            ):
                publish_values(
                    client,
                    wifi_data,
                    cpu_temp,
                    uptime,
                    active_wifi,
                    active_rssi,
                    ip_address,
                    update_select_state=True,
                )

            print(
                wifi_data,
                cpu_temp,
                uptime,
                active_wifi,
                active_rssi,
                ip_address,
            )
            last_poll = now


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Program stopped.")
