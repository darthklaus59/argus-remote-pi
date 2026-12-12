#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ==============================================================================
# Script Name: wittyPi_mqtt.py
# Version: V1.7.0
# Description:
# Reads real Witty Pi telemetry, CPU temperature, voltage thresholds, and RTC/System
# time status from /opt/wittypi, calculates LiFePO4 battery SoC with dynamic
# IR-drop compensation, controls configurable 2-channel on/off GPIO lights (no PWM),
# runs a local fail-safe alarm & siren state machine (GPIO 23 active-LOW button,
# GPIO 24 active-LOW loop monitor, GPIO 25 active-LOW siren with 30s grace/entry
# window, button disarm within 30s, tamper & panel state handling, and hard
# 180s auto-cutoff), reports OS APT updates, reboot status, and cloudflared
# version, publishes values via MQTT with TLS (Port 18830), and registers
# entities in Home Assistant via MQTT Discovery.
# ==============================================================================

import os
import re
import ssl
import json
import subprocess
import time
import datetime
import threading
from enum import Enum
from collections import deque
from gpiozero import OutputDevice, Button
import paho.mqtt.client as mqtt

# ==============================================================================
# Script & MQTT configuration
# ==============================================================================

VERSION = "1.7.0"

MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 18830

# Load MQTT credentials from environment
MQTT_BROKER = os.environ.get("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "18830"))
MQTT_USERNAME = os.environ["MQTT_USERNAME"]
MQTT_PASSWORD = os.environ["MQTT_PASSWORD"]

MQTT_TOPIC_PREFIX = "argus/wittypi"
LIGHT_TOPIC_PREFIX = "argus/light"
ALARM_TOPIC_PREFIX = "argus/alarm"

POLL_INTERVAL = 60
TICK_INTERVAL = 1.0

GRACE_SECONDS = 30.0
ENTRY_DELAY_SECONDS = 30.0
MAX_SIREN_SECONDS = 180.0  # Legal/safety maximum runtime: 3 minutes

STATUS_TOPIC = f"{MQTT_TOPIC_PREFIX}/status"
LAST_SEEN_TOPIC = f"{MQTT_TOPIC_PREFIX}/last_seen"
VERSION_TOPIC = f"{MQTT_TOPIC_PREFIX}/version"
CLOUDFLARED_VERSION_TOPIC = f"{MQTT_TOPIC_PREFIX}/cloudflared_version"

VIN_TOPIC = f"{MQTT_TOPIC_PREFIX}/vin"
VOUT_TOPIC = f"{MQTT_TOPIC_PREFIX}/vout"
IOUT_TOPIC = f"{MQTT_TOPIC_PREFIX}/iout"
TEMP_TOPIC = f"{MQTT_TOPIC_PREFIX}/temperature"
CPU_TEMP_TOPIC = f"{MQTT_TOPIC_PREFIX}/cpu_temperature"
LOW_VOLTAGE_TOPIC = f"{MQTT_TOPIC_PREFIX}/low_voltage_threshold"
RECOVERY_VOLTAGE_TOPIC = f"{MQTT_TOPIC_PREFIX}/recovery_voltage_threshold"
UPTIME_TOPIC = f"{MQTT_TOPIC_PREFIX}/uptime"

# OS package update & reboot status topics
APT_UPDATES_TOPIC = f"{MQTT_TOPIC_PREFIX}/apt_updates"
REBOOT_REQUIRED_TOPIC = f"{MQTT_TOPIC_PREFIX}/reboot_required"
APT_UPGRADE_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/apt_upgrade"

# Time status & command topics
SYS_TIME_TOPIC = f"{MQTT_TOPIC_PREFIX}/system_time"
RTC_TIME_TOPIC = f"{MQTT_TOPIC_PREFIX}/rtc_time"
TIME_SYNC_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/time_sync"

# Battery SoC & Remote Pack Count Configuration (1 = 12.8V, 2 = 25.6V)
BATTERY_SOC_TOPIC = f"{MQTT_TOPIC_PREFIX}/battery_soc"
BATTERY_PACKS_SET_TOPIC = f"{MQTT_TOPIC_PREFIX}/battery_packs/set"
BATTERY_PACKS_STATE_TOPIC = f"{MQTT_TOPIC_PREFIX}/battery_packs/state"

REBOOT_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/reboot"
REFRESH_COMMAND_TOPIC = f"{MQTT_TOPIC_PREFIX}/command/refresh"

# Local alarm, door, tamper, fire, panel, garage grace, button, loop & siren topics
ALARM_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/state"
ALARM_SIREN_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/siren/state"
ALARM_SIREN_SET_TOPIC = f"{ALARM_TOPIC_PREFIX}/siren/set"
ALARM_LOOP_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/loop/state"
ALARM_BUTTON_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/button/state"
ALARM_GRACE_ACTIVE_TOPIC = f"{ALARM_TOPIC_PREFIX}/grace/active"
ALARM_GRACE_START_TOPIC = f"{ALARM_TOPIC_PREFIX}/grace/start"
ALARM_DOOR_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/door/state"
ALARM_TAMPER_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/tamper/state"
ALARM_MOTION_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/motion/state"
ALARM_FIRE_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/fire/state"
ALARM_PANEL_STATE_TOPIC = f"{ALARM_TOPIC_PREFIX}/panel/state"
ALARM_PANEL_COMMAND_TOPIC = f"{ALARM_TOPIC_PREFIX}/panel/command"
ALARM_RESET_COMMAND_TOPIC = f"{ALARM_TOPIC_PREFIX}/command/reset"

# Zigbee2MQTT bridge devices topic for dynamic sensor discovery
ZIGBEE_BRIDGE_DEVICES_TOPIC = "argus/bridge/devices"

# Locks to serialize MQTT publishes and APT upgrade operations
publish_lock = threading.Lock()
alarm_lock = threading.Lock()
apt_lock = threading.Lock()

# Global state for battery pack count, rolling voltage average, and APT counts
battery_packs = 1
voltage_buffer = deque(maxlen=5)
cached_apt_updates = 0

# ==============================================================================
# GPIO Light & Alarm Hardware Configuration
# ==============================================================================

LIGHT_CHANNELS_CONFIG = [
    {
        "id": "light_1",
        "name": "Argus Light Channel 1",
        "gpio_pin": 27,
        "active_low": True,
        "initial_state": False,
    },
    {
        "id": "light_2",
        "name": "Argus Light Channel 2",
        "gpio_pin": 22,
        "active_low": True,
        "initial_state": False,
    },
]

# Local hardware alarm pins (active-LOW)
HIDDEN_BUTTON_GPIO = 23      # Active-LOW momentary button to disarm/acknowledge locally
CURRENT_LOOP_GPIO = 24       # Active-LOW closed loop (LOW = intact, HIGH/open = tamper/cut)
SIREN_RELAY_GPIO = 25        # Active-LOW siren relay/MOSFET output (LOW = ON, HIGH = OFF)

# ==============================================================================
# Home Assistant MQTT Discovery
# ==============================================================================

HA_DISCOVERY_PREFIX = "homeassistant"
DEVICE_IDENTIFIER = "argus_witty_pi"

DEVICE_INFO = {
    "identifiers": [DEVICE_IDENTIFIER],
    "name": "Argus Witty Pi Power Management",
    "manufacturer": "UUGear / Dun Cat",
    "model": "Witty Pi 4",
}

WITTY_PI_DIR = "/opt/wittypi"

# ==============================================================================
# LiFePO4 State of Charge (SoC) Calculation
# ==============================================================================

def calculate_lifepo4_soc(voltage: float, packs: int = 1) -> int:
    if voltage <= 0.0:
        return 0

    v_norm = voltage / float(packs)

    curve = [
        (10.50, 0),
        (12.00, 10),
        (12.80, 20),
        (13.00, 30),
        (13.10, 40),
        (13.20, 50),
        (13.25, 60),
        (13.30, 70),
        (13.35, 80),
        (13.40, 90),
        (13.60, 100),
    ]

    if v_norm <= curve[0][0]:
        return 0
    if v_norm >= curve[-1][0]:
        return 100

    for i in range(len(curve) - 1):
        v1, soc1 = curve[i]
        v2, soc2 = curve[i + 1]
        if v1 <= v_norm <= v2:
            soc = soc1 + (v_norm - v1) * (soc2 - soc1) / (v2 - v1)
            return int(round(soc))

    return 0

# ==============================================================================
# OS Package Update, Reboot & Cloudflared Version Helpers
# ==============================================================================

def get_cloudflared_version() -> str:
    # Query installed cloudflared binary version (not managed via standard Debian APT)
    try:
        res = subprocess.run(
            ["cloudflared", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=True,
        )
        output = (res.stdout or res.stderr).strip()
        match = re.search(r"version\s+([0-9][^\s,]+)", output, re.IGNORECASE)
        if match:
            return match.group(1)
        return output.splitlines()[0] if output else "unknown"
    except FileNotFoundError:
        return "not installed"
    except Exception as e:
        print("Error reading cloudflared version:", e)
        return "unknown"

def check_apt_updates(refresh_cache: bool = True) -> int:
    # Refresh APT package metadata and count upgradable packages
    with apt_lock:
        try:
            if refresh_cache:
                subprocess.run(
                    ["apt-get", "update", "-qq"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=60,
                    check=True,
                )
            res = subprocess.run(
                ["apt", "list", "--upgradable"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
                check=True,
            )
            count = sum(
                1 for line in res.stdout.splitlines()
                if "upgradable" in line and not line.startswith("Listing...")
            )
            return count
        except Exception as e:
            print("Error checking APT updates:", e)
            return cached_apt_updates

def is_reboot_required() -> bool:
    # Check whether Debian Trixie created the reboot-required marker file
    return os.path.exists("/var/run/reboot-required")

def run_apt_upgrade() -> bool:
    # Run non-interactive system package upgrade safely
    with apt_lock:
        try:
            env = os.environ.copy()
            env["DEBIAN_FRONTEND"] = "noninteractive"
            subprocess.run(
                ["apt-get", "update", "-qq"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=60,
                env=env,
                check=True,
            )
            subprocess.run(
                [
                    "apt-get",
                    "upgrade",
                    "-y",
                    "-o",
                    "Dpkg::Options::=--force-confdef",
                    "-o",
                    "Dpkg::Options::=--force-confold",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=600,
                env=env,
                check=True,
            )
            return True
        except Exception as e:
            print("Error running APT upgrade:", e)
            return False

# ==============================================================================
# Witty Pi Hardware Reader & Time Utility Wrapper
# ==============================================================================

class WittyPiReader:
    def __init__(self):
        print(f"WittyPiReader initialized. Target directory: {WITTY_PI_DIR}")

    def _run_utility(self, func_name):
        try:
            cmd = f'cd "{WITTY_PI_DIR}" && source ./utilities.sh && {func_name}'
            result = subprocess.run(
                ["bash", "-c", cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5,
                check=True
            )
            return result.stdout.strip()
        except Exception as e:
            print(f"Error executing {func_name}: {e}")
            return None

    def _get_voltage_threshold(self, func_name: str, fallback: float) -> float:
        raw_val = self._run_utility(func_name)
        if not raw_val:
            return fallback

        lines = [line.strip() for line in raw_val.splitlines() if line.strip()]
        if not lines:
            return fallback

        last_line = lines[-1]
        if last_line.lower() == "disabled":
            return fallback

        cleaned_val = last_line.rstrip("Vv").strip()
        try:
            return float(cleaned_val)
        except ValueError:
            print(f"Could not parse {func_name} value '{last_line}', using fallback {fallback}V")
            return fallback

    def get_input_voltage(self):
        val = self._run_utility("get_input_voltage")
        try:
            return float(val) if val else 0.0
        except ValueError:
            return 0.0

    def get_output_voltage(self):
        val = self._run_utility("get_output_voltage")
        try:
            return float(val) if val else 0.0
        except ValueError:
            return 0.0

    def get_output_current(self):
        val = self._run_utility("get_output_current")
        try:
            return float(val) if val else 0.0
        except ValueError:
            return 0.0

    def get_temperature_value(self):
        val = self._run_utility("get_temperature")
        if not val:
            return 0.0
        try:
            clean_val = val.split("°C")[0].strip()
            return float(clean_val)
        except Exception:
            return 0.0

    def get_cpu_temp(self):
        try:
            with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
                temp = float(f.read().strip()) / 1000.0
            return temp
        except Exception as e:
            print("Error reading CPU temperature:", e)
            return 0.0

    def get_low_voltage_threshold(self):
        return self._get_voltage_threshold("get_low_voltage_threshold", fallback=11.4)

    def get_recovery_voltage_threshold(self):
        return self._get_voltage_threshold("get_recovery_voltage_threshold", fallback=12.9)

    def get_uptime(self):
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
            print("Error reading uptime:", e)
            return None

    def get_system_time(self):
        return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z")

    def get_rtc_time(self):
        val = self._run_utility("get_rtc_time")
        return val if val else "Unknown"

    def sync_network_time(self):
        return self._run_utility("sync_network_time")

    def write_system_to_rtc(self):
        return self._run_utility("write_system_time_to_rtc")

    def write_rtc_to_system(self):
        return self._run_utility("write_rtc_time_to_system")

witty_reader = WittyPiReader()

# ==============================================================================
# GPIO Light Controller (Pure On/Off Switch, No PWM)
# ==============================================================================

class GpioLightChannel:
    def __init__(self, cfg: dict, base_topic: str):
        self.id: str = cfg["id"]
        self.name: str = cfg.get("name", self.id)
        self.gpio_pin: int = int(cfg["gpio_pin"])
        self.active_low: bool = bool(cfg.get("active_low", True))

        self.command_topic = f"{base_topic}/{self.id}/set"
        self.state_topic = f"{base_topic}/{self.id}/state"

        self.device = OutputDevice(
            pin=self.gpio_pin,
            active_high=not self.active_low,
            initial_value=bool(cfg.get("initial_state", False)),
        )

    @property
    def is_on(self) -> bool:
        return bool(self.device.is_active)

    def set_state(self, state_on: bool) -> None:
        if state_on:
            self.device.on()
        else:
            self.device.off()

    def close(self) -> None:
        self.device.close()


class LightController:
    def __init__(self, channels_cfg: list, base_topic: str):
        self.channels = {}
        self.topic_to_channel = {}
        for cfg in channels_cfg:
            ch = GpioLightChannel(cfg, base_topic)
            self.channels[ch.id] = ch
            self.topic_to_channel[ch.command_topic] = ch

    def subscribe_all(self, client) -> None:
        for ch in self.channels.values():
            client.subscribe(ch.command_topic, qos=1)
            print(f"Subscribed to light command topic: {ch.command_topic} (GPIO {ch.gpio_pin})")

    def publish_states(self, client) -> None:
        for ch in self.channels.values():
            state_str = "ON" if ch.is_on else "OFF"
            client.publish(ch.state_topic, state_str, qos=1, retain=True)

    @staticmethod
    def _parse_payload(payload: str):
        text = payload.strip()
        upper = text.upper()
        if upper in ("ON", "TRUE", "1"):
            return True
        if upper in ("OFF", "FALSE", "0"):
            return False
        if text.startswith("{"):
            try:
                data = json.loads(text)
                if isinstance(data, dict) and "state" in data:
                    return LightController._parse_payload(str(data["state"]))
            except json.JSONDecodeError:
                return None
        return None

    def handle_message(self, client, topic: str, payload: str) -> bool:
        ch = self.topic_to_channel.get(topic)
        if ch is None:
            return False
        target = self._parse_payload(payload)
        if target is None:
            print(f"Ignoring invalid light payload '{payload}' on {topic}")
            return True
        ch.set_state(target)
        client.publish(ch.state_topic, "ON" if ch.is_on else "OFF", qos=1, retain=True)
        print(f"Light '{ch.id}' (GPIO {ch.gpio_pin}) set to {'ON' if ch.is_on else 'OFF'}")
        return True

    def close_all(self) -> None:
        for ch in self.channels.values():
            try:
                ch.close()
            except Exception as e:
                print(f"Error closing GPIO for light '{ch.id}': {e}")


light_controller = LightController(LIGHT_CHANNELS_CONFIG, LIGHT_TOPIC_PREFIX)

# ==============================================================================
# Local Alarm, Active-LOW Button, Current Loop & GPIO 25 Siren Controller
# ==============================================================================

class AlarmState(Enum):
    IDLE = "idle"
    ENTRY_DELAY = "entry_delay"
    INTRUSION = "intrusion"
    FIRE = "fire"
    TAMPER = "tamper"


class LocalAlarmController:
    def __init__(
        self,
        siren_pin: int = SIREN_RELAY_GPIO,
        button_pin: int = HIDDEN_BUTTON_GPIO,
        loop_pin: int = CURRENT_LOOP_GPIO,
        grace_seconds: float = GRACE_SECONDS,
        entry_delay_seconds: float = ENTRY_DELAY_SECONDS,
        max_siren_seconds: float = MAX_SIREN_SECONDS,
    ):
        self.siren_pin = siren_pin
        self.button_pin = button_pin
        self.loop_pin = loop_pin
        self.grace_seconds = grace_seconds
        self.entry_delay_seconds = entry_delay_seconds
        self.max_siren_seconds = max_siren_seconds

        # Active-LOW siren relay/MOSFET: active_high=False -> inactive is HIGH, active is LOW
        self.siren_device = OutputDevice(
            pin=self.siren_pin,
            active_high=False,
            initial_value=False,
        )

        # Active-LOW hidden button (pulled HIGH internally, closed to GND when pressed)
        self.button_device = Button(
            pin=self.button_pin,
            pull_up=True,
            bounce_time=0.08,
        )
        self.button_device.when_pressed = self._on_button_pressed_cb
        self.button_device.when_released = self._on_button_released_cb

        # Active-LOW closed current loop (pulled HIGH internally; LOW = closed/intact, HIGH = open/broken)
        self.loop_device = Button(
            pin=self.loop_pin,
            pull_up=True,
            bounce_time=0.08,
        )
        self.loop_device.when_released = self._on_loop_broken_cb
        self.loop_device.when_pressed = self._on_loop_restored_cb

        self.state = AlarmState.IDLE
        self.panel_state = "disarmed"
        self.grace_until = 0.0
        self.entry_deadline = 0.0
        self.siren_started_at = 0.0
        self.siren_on = False
        self.intrusion_latched = False
        self.fire_active = False
        self.tamper_active = False
        self.loop_intact = bool(self.loop_device.is_pressed)
        self.button_closed = bool(self.button_device.is_pressed)

        self._mqtt_client = None
        self._last_published_signature = None

    def attach_mqtt_client(self, client) -> None:
        self._mqtt_client = client

    def init_safe(self) -> None:
        with alarm_lock:
            self._set_siren(False, time.monotonic())
            self.state = AlarmState.IDLE
            self.grace_until = 0.0
            self.entry_deadline = 0.0
            self.intrusion_latched = False
            self.fire_active = False
            self.tamper_active = False
            self.loop_intact = bool(self.loop_device.is_pressed)
            self.button_closed = bool(self.button_device.is_pressed)
            if not self.loop_intact:
                self._trigger_tamper_locked(time.monotonic())
        self.publish_alarm_state(force=True)

    def _is_panel_armed(self) -> bool:
        # Intrusion entry delay only applies when the Home Assistant panel is armed
        return self.panel_state in (
            "armed_away",
            "armed_home",
            "armed_night",
            "armed_vacation",
            "armed_custom_bypass",
            "pending",
            "triggered",
        )

    def set_panel_state(self, new_state: str) -> None:
        # Synchronize armed/disarmed state reported by Home Assistant
        normalized = new_state.strip().lower()
        with alarm_lock:
            self.panel_state = normalized
            print(f"Alarm panel state updated to: {self.panel_state}")
            if normalized == "disarmed":
                self.entry_deadline = 0.0
                self.intrusion_latched = False
                if self.state in (AlarmState.ENTRY_DELAY, AlarmState.INTRUSION):
                    self._set_siren(False, time.monotonic())
                    if self.fire_active:
                        self.state = AlarmState.FIRE
                    elif self.tamper_active or not self.loop_intact:
                        self.state = AlarmState.TAMPER
                    else:
                        self.state = AlarmState.IDLE
        self.publish_alarm_state(force=True)

    def _on_button_pressed_cb(self) -> None:
        print(f"Hidden alarm button CLOSED on GPIO {self.button_pin} (active-LOW).")
        with alarm_lock:
            self.button_closed = True
        self.acknowledge_or_disarm()

    def _on_button_released_cb(self) -> None:
        print(f"Hidden alarm button OPEN/released on GPIO {self.button_pin} (active-LOW).")
        with alarm_lock:
            self.button_closed = False
        self.publish_alarm_state(force=True)

    def _on_loop_broken_cb(self) -> None:
        print(f"Current/tamper loop OPEN on GPIO {self.loop_pin}!")
        with alarm_lock:
            self.loop_intact = False
            self._trigger_tamper_locked(time.monotonic())
        self.publish_alarm_state(force=True)

    def _on_loop_restored_cb(self) -> None:
        print(f"Current/tamper loop CLOSED/intact on GPIO {self.loop_pin}.")
        with alarm_lock:
            self.loop_intact = True
        self.publish_alarm_state(force=True)

    def _trigger_tamper_locked(self, now: float) -> None:
        self.state = AlarmState.TAMPER
        self._set_siren(True, now)

    def start_grace_window(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        with alarm_lock:
            self.grace_until = current + self.grace_seconds
            if self.state == AlarmState.ENTRY_DELAY:
                self.state = AlarmState.IDLE
                self.entry_deadline = 0.0
        print(f"Garage grace window started for {self.grace_seconds:.0f}s.")
        self.publish_alarm_state(force=True)

    def handle_door_open(self, now: float | None = None) -> None:
        # Door opening without disarming within ENTRY_DELAY_SECONDS (30s) triggers alarm
        current = time.monotonic() if now is None else now
        with alarm_lock:
            if not self._is_panel_armed():
                print(f"Door opened while panel is '{self.panel_state}'; entry delay skipped.")
                return
            if current <= self.grace_until:
                print("Door opened within 30s garage grace window; entry delay suppressed.")
                return
            if self.state in (AlarmState.FIRE, AlarmState.TAMPER, AlarmState.INTRUSION):
                return
            if not self.intrusion_latched and self.state == AlarmState.IDLE:
                self.state = AlarmState.ENTRY_DELAY
                self.entry_deadline = current + self.entry_delay_seconds
                print(f"Door opened: {self.entry_delay_seconds:.0f}s entry delay started (press button to disarm).")
        self.publish_alarm_state(force=True)

    def handle_door_closed(self) -> None:
        with alarm_lock:
            self.intrusion_latched = False
            if self.state == AlarmState.ENTRY_DELAY:
                self.state = AlarmState.IDLE
                self.entry_deadline = 0.0
            elif self.state == AlarmState.INTRUSION:
                self._set_siren(False, time.monotonic())
                if self.fire_active:
                    self.state = AlarmState.FIRE
                elif self.tamper_active or not self.loop_intact:
                    self.state = AlarmState.TAMPER
                else:
                    self.state = AlarmState.IDLE
        self.publish_alarm_state(force=True)

    def handle_tamper_sensor(self, active: bool, now: float | None = None) -> None:
        # Handle external contact/tamper binary sensor state changes (always active)
        current = time.monotonic() if now is None else now
        with alarm_lock:
            self.tamper_active = active
            if active:
                print("External tamper sensor triggered!")
                self._trigger_tamper_locked(current)
            elif self.state == AlarmState.TAMPER and self.loop_intact:
                self._set_siren(False, current)
                self.state = AlarmState.FIRE if self.fire_active else AlarmState.IDLE
        self.publish_alarm_state(force=True)

    def handle_motion_detected(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        with alarm_lock:
            if not self._is_panel_armed():
                return
            if current <= self.grace_until:
                return
            if self.state in (AlarmState.FIRE, AlarmState.TAMPER, AlarmState.INTRUSION):
                return
            if not self.intrusion_latched and self.state == AlarmState.IDLE:
                self.state = AlarmState.ENTRY_DELAY
                self.entry_deadline = current + self.entry_delay_seconds
        self.publish_alarm_state(force=True)

    def handle_fire_alarm(self, active: bool, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        with alarm_lock:
            self.fire_active = active
            if active:
                self.state = AlarmState.FIRE
                self._set_siren(True, current)
            elif self.state == AlarmState.FIRE:
                self._set_siren(False, current)
                if self.tamper_active or not self.loop_intact:
                    self.state = AlarmState.TAMPER
                else:
                    self.state = AlarmState.IDLE
        self.publish_alarm_state(force=True)

    def set_siren_manual(self, active: bool, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        with alarm_lock:
            if active:
                if self.state == AlarmState.IDLE:
                    self.state = AlarmState.INTRUSION
                self._set_siren(True, current)
            else:
                self._set_siren(False, current)
                if self.state == AlarmState.INTRUSION:
                    if self.fire_active:
                        self.state = AlarmState.FIRE
                    elif self.tamper_active or not self.loop_intact:
                        self.state = AlarmState.TAMPER
                    else:
                        self.state = AlarmState.IDLE
        self.publish_alarm_state(force=True)

    def acknowledge_or_disarm(self) -> None:
        # Acknowledge locally and request Home Assistant panel disarm.
        should_disarm_panel = False

        with alarm_lock:
            now = time.monotonic()

            if self.fire_active:
                print("Fire sensor still active; acknowledgement ignored.")
            else:
                self._set_siren(False, now)
                self.entry_deadline = 0.0
                self.grace_until = 0.0
                self.intrusion_latched = False

                if self.state in (
                    AlarmState.ENTRY_DELAY,
                    AlarmState.INTRUSION,
                    AlarmState.TAMPER,
                ):
                    self.state = AlarmState.IDLE

                self.panel_state = "disarmed"
                should_disarm_panel = True

        # Publish outside alarm_lock to prevent recursive locking.
        self.publish_alarm_state(force=True)

        if should_disarm_panel and self._mqtt_client is not None:
            try:
                self._mqtt_client.publish(
                    ALARM_PANEL_COMMAND_TOPIC,
                    "DISARM",
                    qos=1,
                    retain=False,
                )
            except Exception as e:
                print(f"Error publishing panel DISARM command: {e}")

    def tick(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        state_changed = False

        with alarm_lock:
            prev_state = self.state
            prev_siren = self.siren_on
            prev_loop = self.loop_intact
            prev_btn = self.button_closed

            self.loop_intact = bool(self.loop_device.is_pressed)
            self.button_closed = bool(self.button_device.is_pressed)

            if self.grace_until > 0.0 and current > self.grace_until:
                self.grace_until = 0.0
                state_changed = True

            # Trigger intrusion alarm once 30s entry delay expires without button press
            if self.state == AlarmState.ENTRY_DELAY and current >= self.entry_deadline:
                print("30s entry delay expired without button disarm; triggering INTRUSION alarm.")
                self.state = AlarmState.INTRUSION
                self.entry_deadline = 0.0
                self._set_siren(True, current)

            if self.siren_on and (current - self.siren_started_at) >= self.max_siren_seconds:
                print(f"Max siren duration ({self.max_siren_seconds:.0f}s) reached; forcing siren OFF.")
                self._set_siren(False, current)
                if self.state == AlarmState.INTRUSION:
                    self.intrusion_latched = True
                if self.state in (AlarmState.INTRUSION, AlarmState.TAMPER):
                    self.state = AlarmState.IDLE

            if (
                self.state != prev_state
                or self.siren_on != prev_siren
                or self.loop_intact != prev_loop
                or self.button_closed != prev_btn
            ):
                state_changed = True

        if state_changed:
            self.publish_alarm_state()

    def _set_siren(self, active: bool, now: float) -> None:
        if active:
            if not self.siren_on:
                self.siren_started_at = now
            self.siren_on = True
            self.siren_device.on()
            print(f"Siren ON (GPIO {self.siren_pin}, active-LOW, max {self.max_siren_seconds:.0f}s)")
        else:
            self.siren_on = False
            self.siren_started_at = 0.0
            self.siren_device.off()
            print(f"Siren OFF (GPIO {self.siren_pin}, active-LOW)")

    def publish_alarm_state(self, force: bool = False) -> None:
        if self._mqtt_client is None:
            return
        with alarm_lock:
            grace_active = time.monotonic() <= self.grace_until
            sig = (self.state.value, self.siren_on, self.loop_intact, self.button_closed, grace_active)
            if not force and sig == self._last_published_signature:
                return
            self._last_published_signature = sig

        try:
            self._mqtt_client.publish(ALARM_STATE_TOPIC, sig[0], qos=1, retain=True)
            self._mqtt_client.publish(ALARM_SIREN_STATE_TOPIC, "ON" if sig[1] else "OFF", qos=1, retain=True)
            self._mqtt_client.publish(ALARM_LOOP_STATE_TOPIC, "ON" if sig[2] else "OFF", qos=1, retain=True)
            self._mqtt_client.publish(ALARM_BUTTON_STATE_TOPIC, "ON" if sig[3] else "OFF", qos=1, retain=True)
            self._mqtt_client.publish(ALARM_GRACE_ACTIVE_TOPIC, "ON" if sig[4] else "OFF", qos=1, retain=True)
        except Exception as e:
            print(f"Error publishing alarm state: {e}")

    def close(self) -> None:
        try:
            self.siren_device.off()
            self.siren_device.close()
        except Exception as e:
            print(f"Error closing siren GPIO: {e}")
        try:
            self.button_device.close()
        except Exception as e:
            print(f"Error closing button GPIO: {e}")
        try:
            self.loop_device.close()
        except Exception as e:
            print(f"Error closing loop GPIO: {e}")


alarm_controller = LocalAlarmController()

# ==============================================================================
# Dynamic Zigbee2MQTT Device Discovery & Payload Handler
# ==============================================================================

contact_topics = set()
tamper_topics = set()
motion_topics = set()
subscribed_device_topics = set()

last_contact_state = {}
last_tamper_state = {}
last_occupancy_state = {}


def update_dynamic_zigbee_devices(client, payload: str) -> None:
    # Parse argus/bridge/devices and subscribe dynamically to contact/tamper/motion topics
    global contact_topics, tamper_topics, motion_topics
    try:
        devices = json.loads(payload)
        if not isinstance(devices, list):
            return

        new_contact = set()
        new_tamper = set()
        new_motion = set()

        for dev in devices:
            if not isinstance(dev, dict):
                continue
            if dev.get("type") == "Coordinator" or dev.get("disabled"):
                continue

            friendly_name = dev.get("friendly_name")
            if not friendly_name:
                continue

            topic = f"argus/{friendly_name}"
            definition = dev.get("definition") or {}
            exposes = definition.get("exposes") or []

            exposed_props = set()

            def _collect_props(items):
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    prop = item.get("property")
                    if prop:
                        exposed_props.add(prop)
                    if isinstance(item.get("features"), list):
                        _collect_props(item["features"])

            _collect_props(exposes)

            if "contact" in exposed_props:
                new_contact.add(topic)
            if "tamper" in exposed_props:
                new_tamper.add(topic)
            if "occupancy" in exposed_props:
                new_motion.add(topic)

        contact_topics = new_contact
        tamper_topics = new_tamper
        motion_topics = new_motion

        target_topics = contact_topics | tamper_topics | motion_topics
        for t in sorted(target_topics - subscribed_device_topics):
            client.subscribe(t, qos=1)
            subscribed_device_topics.add(t)
            print(f"Dynamically subscribed to Zigbee device topic: {t}")

        print(
            f"Dynamic Zigbee map updated -> contact: {sorted(contact_topics)}, "
            f"tamper: {sorted(tamper_topics)}, motion: {sorted(motion_topics)}"
        )
    except Exception as e:
        print(f"Error parsing Zigbee2MQTT bridge devices payload: {e}")


def handle_dynamic_zigbee_message(topic: str, payload: str) -> bool:
    # Evaluate JSON state payloads for dynamically discovered Zigbee sensors
    if topic not in subscribed_device_topics:
        return False

    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return False

    if not isinstance(data, dict):
        return True

    if topic in contact_topics and "contact" in data:
        contact_val = bool(data["contact"])
        prev_val = last_contact_state.get(topic)
        if prev_val != contact_val:
            last_contact_state[topic] = contact_val
            if prev_val is not None:
                if contact_val:
                    alarm_controller.handle_door_closed()
                else:
                    alarm_controller.handle_door_open()

    if topic in tamper_topics and "tamper" in data:
        tamper_val = bool(data["tamper"])
        prev_val = last_tamper_state.get(topic)
        if prev_val != tamper_val:
            last_tamper_state[topic] = tamper_val
            if prev_val is not None or tamper_val:
                alarm_controller.handle_tamper_sensor(tamper_val)

    if topic in motion_topics and "occupancy" in data:
        occ_val = bool(data["occupancy"])
        prev_val = last_occupancy_state.get(topic)
        if prev_val != occ_val:
            last_occupancy_state[topic] = occ_val
            if occ_val:
                alarm_controller.handle_motion_detected()

    return True

# ==============================================================================
# MQTT Callbacks & Status
# ==============================================================================

def publish_apt_status(client, refresh_cache: bool = False):
    # Publish pending APT update count and reboot-required binary state
    global cached_apt_updates
    try:
        cached_apt_updates = check_apt_updates(refresh_cache=refresh_cache)
        reboot_flag = "ON" if is_reboot_required() else "OFF"
        client.publish(APT_UPDATES_TOPIC, str(cached_apt_updates), qos=0, retain=True)
        client.publish(REBOOT_REQUIRED_TOPIC, reboot_flag, qos=0, retain=True)
    except Exception as e:
        print("Error publishing APT/reboot status:", e)

def _run_upgrade_worker(client):
    # Execute apt upgrade in a background thread so MQTT loop stays responsive
    print("Starting APT upgrade via MQTT command...")
    ok = run_apt_upgrade()
    print(f"APT upgrade finished with status: {ok}")
    publish_apt_status(client, refresh_cache=True)

def publish_heartbeat(client):
    try:
        last_seen = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        client.publish(STATUS_TOPIC, "online", qos=1, retain=True)
        client.publish(LAST_SEEN_TOPIC, last_seen, qos=1, retain=True)
    except Exception as e:
        print(f"Error publishing heartbeat: {e}")

def on_connect(client, userdata, flags, reason_code, properties=None):
    print(f"Connected to MQTT Broker (reason_code={reason_code}). Subscribing to topics...")
    alarm_controller.attach_mqtt_client(client)
    client.subscribe(REBOOT_COMMAND_TOPIC, qos=0)
    client.subscribe(APT_UPGRADE_COMMAND_TOPIC, qos=1)
    client.subscribe(BATTERY_PACKS_SET_TOPIC, qos=1)
    client.subscribe(BATTERY_PACKS_STATE_TOPIC, qos=1)
    client.subscribe(TIME_SYNC_COMMAND_TOPIC, qos=0)
    client.subscribe(REFRESH_COMMAND_TOPIC, qos=0)
    client.subscribe(ALARM_SIREN_SET_TOPIC, qos=1)
    client.subscribe(ALARM_GRACE_START_TOPIC, qos=1)
    client.subscribe(ALARM_DOOR_STATE_TOPIC, qos=1)
    client.subscribe(ALARM_TAMPER_STATE_TOPIC, qos=1)
    client.subscribe(ALARM_MOTION_STATE_TOPIC, qos=1)
    client.subscribe(ALARM_FIRE_STATE_TOPIC, qos=1)
    client.subscribe(ALARM_PANEL_STATE_TOPIC, qos=1)
    client.subscribe(ALARM_RESET_COMMAND_TOPIC, qos=1)
    client.subscribe(ZIGBEE_BRIDGE_DEVICES_TOPIC, qos=1)
    for t in sorted(subscribed_device_topics):
        client.subscribe(t, qos=1)
    light_controller.subscribe_all(client)
    light_controller.publish_states(client)
    alarm_controller.publish_alarm_state(force=True)

def on_message(client, userdata, msg):
    global battery_packs
    try:
        payload = msg.payload.decode("utf-8", errors="ignore").strip()
        upper = payload.upper()
        print("MQTT message received:", msg.topic, payload)

        if msg.topic == ZIGBEE_BRIDGE_DEVICES_TOPIC:
            update_dynamic_zigbee_devices(client, payload)
            return

        if handle_dynamic_zigbee_message(msg.topic, payload):
            return

        if light_controller.handle_message(client, msg.topic, payload):
            return

        if msg.topic == REBOOT_COMMAND_TOPIC and upper == "PRESS":
            print("Reboot command received via Witty Pi controller.")
            time.sleep(1)
            subprocess.Popen(["sudo", "/sbin/reboot"])

        elif msg.topic == APT_UPGRADE_COMMAND_TOPIC and upper == "PRESS":
            # Run upgrade asynchronously so MQTT keepalive and alarm ticks are not blocked
            threading.Thread(target=_run_upgrade_worker, args=(client,), daemon=True).start()

        elif msg.topic == TIME_SYNC_COMMAND_TOPIC and upper == "PRESS":
            print("Executing Network Time Synchronization...")
            res = witty_reader.sync_network_time()
            print(f"Sync result: {res}")
            publish_values(client)

        elif msg.topic == BATTERY_PACKS_SET_TOPIC:
            if payload in ("1", "2"):
                battery_packs = int(payload)
                client.publish(BATTERY_PACKS_STATE_TOPIC, str(battery_packs), qos=1, retain=True)
                print(f"Battery pack count set remotely to: {battery_packs}")
                publish_values(client)

        elif msg.topic == BATTERY_PACKS_STATE_TOPIC:
            if payload in ("1", "2") and int(payload) != battery_packs:
                battery_packs = int(payload)
                print(f"Restored retained battery pack count: {battery_packs}")

        elif msg.topic == REFRESH_COMMAND_TOPIC and upper == "PRESS":
            print("Manual refresh command received. Refreshing all Witty Pi values...")
            publish_apt_status(client, refresh_cache=True)
            publish_values(client)
            publish_heartbeat(client)

        elif msg.topic == ALARM_GRACE_START_TOPIC and upper in ("PRESS", "ON", "TRUE", "1", "START", "OPEN"):
            alarm_controller.start_grace_window()

        elif msg.topic == ALARM_DOOR_STATE_TOPIC:
            if upper in ("ON", "OPEN", "TRUE", "1"):
                alarm_controller.handle_door_open()
            elif upper in ("OFF", "CLOSED", "CLOSE", "FALSE", "0"):
                alarm_controller.handle_door_closed()

        elif msg.topic == ALARM_TAMPER_STATE_TOPIC:
            if upper in ("ON", "TAMPER", "OPEN", "TRUE", "1"):
                alarm_controller.handle_tamper_sensor(True)
            elif upper in ("OFF", "CLEAR", "CLOSED", "FALSE", "0"):
                alarm_controller.handle_tamper_sensor(False)

        elif msg.topic == ALARM_MOTION_STATE_TOPIC:
            if upper in ("ON", "DETECTED", "OCCUPIED", "TRUE", "1"):
                alarm_controller.handle_motion_detected()

        elif msg.topic == ALARM_FIRE_STATE_TOPIC:
            if upper in ("ON", "FIRE", "SMOKE", "TRUE", "1"):
                alarm_controller.handle_fire_alarm(True)
            elif upper in ("OFF", "CLEAR", "FALSE", "0"):
                alarm_controller.handle_fire_alarm(False)

        elif msg.topic == ALARM_PANEL_STATE_TOPIC:
            alarm_controller.set_panel_state(payload)

        elif msg.topic == ALARM_SIREN_SET_TOPIC:
            if upper in ("ON", "TRUE", "1"):
                alarm_controller.set_siren_manual(True)
            elif upper in ("OFF", "FALSE", "0"):
                alarm_controller.set_siren_manual(False)

        elif msg.topic == ALARM_RESET_COMMAND_TOPIC and upper in ("PRESS", "RESET", "DISARM"):
            alarm_controller.acknowledge_or_disarm()

    except Exception as e:
        print(f"Error handling message: {e}")

# ==============================================================================
# Home Assistant MQTT Discovery Setup
# ==============================================================================

def publish_discovery(client):
    print("Publishing Home Assistant MQTT Discovery for Witty Pi...")

    try:
        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_temp/config", json.dumps({
            "name": "Witty Pi Temperature",
            "unique_id": "argus_witty_temp",
            "state_topic": TEMP_TOPIC,
            "device_class": "temperature",
            "state_class": "measurement",
            "unit_of_measurement": "°C",
            "suggested_display_precision": 2,
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_cpu_temp/config", json.dumps({
            "name": "Witty Pi CPU Temperature",
            "unique_id": "argus_witty_cpu_temp",
            "state_topic": CPU_TEMP_TOPIC,
            "device_class": "temperature",
            "state_class": "measurement",
            "unit_of_measurement": "°C",
            "suggested_display_precision": 2,
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_vin/config", json.dumps({
            "name": "Witty Pi Input Voltage",
            "unique_id": "argus_witty_vin",
            "state_topic": VIN_TOPIC,
            "device_class": "voltage",
            "state_class": "measurement",
            "unit_of_measurement": "V",
            "suggested_display_precision": 2,
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_vout/config", json.dumps({
            "name": "Witty Pi Output Voltage",
            "unique_id": "argus_witty_vout",
            "state_topic": VOUT_TOPIC,
            "device_class": "voltage",
            "state_class": "measurement",
            "unit_of_measurement": "V",
            "suggested_display_precision": 2,
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_iout/config", json.dumps({
            "name": "Witty Pi Output Current",
            "unique_id": "argus_witty_iout",
            "state_topic": IOUT_TOPIC,
            "device_class": "current",
            "state_class": "measurement",
            "unit_of_measurement": "A",
            "suggested_display_precision": 2,
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_low_voltage_threshold/config", json.dumps({
            "name": "Witty Pi Low Voltage Threshold",
            "unique_id": "argus_witty_low_voltage_threshold",
            "state_topic": LOW_VOLTAGE_TOPIC,
            "device_class": "voltage",
            "unit_of_measurement": "V",
            "suggested_display_precision": 2,
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_recovery_voltage_threshold/config", json.dumps({
            "name": "Witty Pi Recovery Voltage Threshold",
            "unique_id": "argus_witty_recovery_voltage_threshold",
            "state_topic": RECOVERY_VOLTAGE_TOPIC,
            "device_class": "voltage",
            "state_class": "measurement",
            "unit_of_measurement": "V",
            "suggested_display_precision": 2,
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_witty_status/config", json.dumps({
            "name": "Witty Pi Online Status",
            "unique_id": "argus_witty_status",
            "state_topic": STATUS_TOPIC,
            "payload_on": "online",
            "payload_off": "offline",
            "device_class": "connectivity",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/button/argus_witty_reboot/config", json.dumps({
            "name": "Witty Pi Host Reboot",
            "unique_id": "argus_witty_reboot",
            "command_topic": REBOOT_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:restart",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_apt_updates/config", json.dumps({
            "name": "Witty Pi Available Updates",
            "unique_id": "argus_witty_apt_updates",
            "state_topic": APT_UPDATES_TOPIC,
            "state_class": "measurement",
            "icon": "mdi:package-up",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_witty_reboot_required/config", json.dumps({
            "name": "Witty Pi Reboot Required",
            "unique_id": "argus_witty_reboot_required",
            "state_topic": REBOOT_REQUIRED_TOPIC,
            "payload_on": "ON",
            "payload_off": "OFF",
            "icon": "mdi:restart-alert",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/button/argus_witty_apt_upgrade/config", json.dumps({
            "name": "Witty Pi Run System Upgrade",
            "unique_id": "argus_witty_apt_upgrade",
            "command_topic": APT_UPGRADE_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:update",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_battery_soc/config", json.dumps({
            "name": "Witty Pi Battery Level",
            "unique_id": "argus_witty_battery_soc",
            "state_topic": BATTERY_SOC_TOPIC,
            "device_class": "battery",
            "state_class": "measurement",
            "unit_of_measurement": "%",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/select/argus_witty_battery_packs/config", json.dumps({
            "name": "Witty Pi Battery Packs (12.8V LiFePO4)",
            "unique_id": "argus_witty_battery_packs",
            "command_topic": BATTERY_PACKS_SET_TOPIC,
            "state_topic": BATTERY_PACKS_STATE_TOPIC,
            "options": ["1", "2"],
            "icon": "mdi:car-battery",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_system_time/config", json.dumps({
            "name": "Witty Pi System Time",
            "unique_id": "argus_witty_system_time",
            "state_topic": SYS_TIME_TOPIC,
            "icon": "mdi:clock-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_rtc_time/config", json.dumps({
            "name": "Witty Pi RTC Time",
            "unique_id": "argus_witty_rtc_time",
            "state_topic": RTC_TIME_TOPIC,
            "icon": "mdi:clock-check-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/button/argus_witty_time_sync/config", json.dumps({
            "name": "Witty Pi Sync Network Time",
            "unique_id": "argus_witty_time_sync",
            "command_topic": TIME_SYNC_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:sync",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/button/argus_witty_refresh/config", json.dumps({
            "name": "Witty Pi Refresh Values",
            "unique_id": "argus_witty_refresh",
            "command_topic": REFRESH_COMMAND_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:refresh",
            "entity_category": "config",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_uptime/config", json.dumps({
            "name": "Witty Pi Uptime",
            "unique_id": "argus_witty_uptime",
            "state_topic": UPTIME_TOPIC,
            "icon": "mdi:clock-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_script_version/config", json.dumps({
            "name": "Witty Pi Script Version",
            "unique_id": "argus_witty_script_version",
            "state_topic": VERSION_TOPIC,
            "icon": "mdi:script-text-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_witty_cloudflared_version/config", json.dumps({
            "name": "Witty Pi Cloudflared Version",
            "unique_id": "argus_witty_cloudflared_version",
            "state_topic": CLOUDFLARED_VERSION_TOPIC,
            "icon": "mdi:cloud-check-outline",
            "entity_category": "diagnostic",
            "device": DEVICE_INFO,
        }), qos=0, retain=True)

        for ch in light_controller.channels.values():
            unique_id = f"argus_witty_{ch.id}"
            client.publish(f"{HA_DISCOVERY_PREFIX}/light/{unique_id}/config", json.dumps({
                "name": ch.name,
                "unique_id": unique_id,
                "command_topic": ch.command_topic,
                "state_topic": ch.state_topic,
                "payload_on": "ON",
                "payload_off": "OFF",
                "device": DEVICE_INFO,
            }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/sensor/argus_alarm_state/config", json.dumps({
            "name": "Argus Alarm State",
            "unique_id": "argus_alarm_state",
            "state_topic": ALARM_STATE_TOPIC,
            "icon": "mdi:shield-alert",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/switch/argus_alarm_siren/config", json.dumps({
            "name": "Argus Alarm Siren",
            "unique_id": "argus_alarm_siren",
            "command_topic": ALARM_SIREN_SET_TOPIC,
            "state_topic": ALARM_SIREN_STATE_TOPIC,
            "payload_on": "ON",
            "payload_off": "OFF",
            "icon": "mdi:alarm-light",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_alarm_loop/config", json.dumps({
            "name": "Argus Cable Loop Intact",
            "unique_id": "argus_alarm_loop",
            "state_topic": ALARM_LOOP_STATE_TOPIC,
            "payload_on": "ON",
            "payload_off": "OFF",
            "icon": "mdi:cable-data",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_alarm_loop_open/config", json.dumps({
            "name": "Argus Cable Loop Open",
            "unique_id": "argus_alarm_loop_open",
            "state_topic": ALARM_LOOP_STATE_TOPIC,
            "payload_on": "OFF",
            "payload_off": "ON",
            "device_class": "tamper",
            "icon": "mdi:alert-circle",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_alarm_button/config", json.dumps({
            "name": "Argus Alarm Button Closed",
            "unique_id": "argus_alarm_button",
            "state_topic": ALARM_BUTTON_STATE_TOPIC,
            "payload_on": "ON",
            "payload_off": "OFF",
            "icon": "mdi:gesture-tap-button",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/binary_sensor/argus_garage_grace/config", json.dumps({
            "name": "Argus Garage 30s Grace Active",
            "unique_id": "argus_garage_grace",
            "state_topic": ALARM_GRACE_ACTIVE_TOPIC,
            "payload_on": "ON",
            "payload_off": "OFF",
            "icon": "mdi:timer-sand",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        client.publish(f"{HA_DISCOVERY_PREFIX}/button/argus_garage_grace_start/config", json.dumps({
            "name": "Argus Garage Start 30s Grace",
            "unique_id": "argus_garage_grace_start",
            "command_topic": ALARM_GRACE_START_TOPIC,
            "payload_press": "PRESS",
            "icon": "mdi:garage-open",
            "device": DEVICE_INFO,
        }), qos=1, retain=True)

        print("Home Assistant MQTT Discovery published successfully.")
    except Exception as e:
        print(f"Error publishing discovery: {e}")

# ==============================================================================
# Publish Sensor Metrics
# ==============================================================================

def publish_values(client):
    with publish_lock:
        try:
            vin = witty_reader.get_input_voltage()
            vout = witty_reader.get_output_voltage()
            iout = witty_reader.get_output_current()
            temp = witty_reader.get_temperature_value()
            cpu_temp = witty_reader.get_cpu_temp()
            low_voltage = witty_reader.get_low_voltage_threshold()
            recovery_voltage = witty_reader.get_recovery_voltage_threshold()
            uptime = witty_reader.get_uptime()
            sys_time = witty_reader.get_system_time()
            rtc_time = witty_reader.get_rtc_time()
            reboot_required = is_reboot_required()
            cloudflared_ver = get_cloudflared_version()

            resistance_factor = 0.15
            effective_vin = vin + (max(0.0, iout) * resistance_factor) if vin > 0.0 else 0.0

            if effective_vin > 0.0:
                voltage_buffer.append(effective_vin)
            avg_vin = (sum(voltage_buffer) / len(voltage_buffer)) if voltage_buffer else effective_vin
            battery_soc = calculate_lifepo4_soc(avg_vin, battery_packs)

            client.publish(VIN_TOPIC, f"{vin:.2f}", qos=0, retain=True)
            client.publish(VOUT_TOPIC, f"{vout:.2f}", qos=0, retain=True)
            client.publish(IOUT_TOPIC, f"{iout:.2f}", qos=0, retain=True)
            client.publish(TEMP_TOPIC, f"{temp:.2f}", qos=0, retain=True)
            client.publish(CPU_TEMP_TOPIC, f"{cpu_temp:.2f}", qos=0, retain=True)
            client.publish(LOW_VOLTAGE_TOPIC, f"{low_voltage:.2f}", qos=0, retain=True)
            client.publish(RECOVERY_VOLTAGE_TOPIC, f"{recovery_voltage:.2f}", qos=0, retain=True)
            client.publish(BATTERY_SOC_TOPIC, str(battery_soc), qos=0, retain=True)
            client.publish(BATTERY_PACKS_STATE_TOPIC, str(battery_packs), qos=0, retain=True)
            client.publish(APT_UPDATES_TOPIC, str(cached_apt_updates), qos=0, retain=True)
            client.publish(REBOOT_REQUIRED_TOPIC, "ON" if reboot_required else "OFF", qos=0, retain=True)
            client.publish(SYS_TIME_TOPIC, sys_time, qos=0, retain=True)
            client.publish(RTC_TIME_TOPIC, rtc_time, qos=0, retain=True)
            client.publish(VERSION_TOPIC, VERSION, qos=0, retain=True)
            client.publish(CLOUDFLARED_VERSION_TOPIC, cloudflared_ver, qos=0, retain=True)
            if uptime:
                client.publish(UPTIME_TOPIC, uptime, qos=0, retain=True)

            light_controller.publish_states(client)
            alarm_controller.publish_alarm_state(force=True)

            print(
                f"Published Metrics -> Vin: {vin:.2f}V, Battery: {battery_soc}% ({battery_packs}x), "
                f"Updates: {cached_apt_updates}, RebootReq: {reboot_required}, cloudflared: {cloudflared_ver}, "
                f"Panel: {alarm_controller.panel_state}, Alarm: {alarm_controller.state.value}, "
                f"Siren: {'ON' if alarm_controller.siren_on else 'OFF'}, "
                f"LoopIntact: {alarm_controller.loop_intact}, ButtonClosed: {alarm_controller.button_closed}"
            )
        except Exception as e:
            print(f"Error publishing values: {e}")

# ==============================================================================
# Main Loop
# ==============================================================================

def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

    client.tls_set(cert_reqs=ssl.CERT_NONE)
    client.tls_insecure_set(True)

    client.will_set(STATUS_TOPIC, "offline", qos=1, retain=True)

    client.on_connect = on_connect
    client.on_message = on_message

    alarm_controller.init_safe()

    print(f"Connecting to MQTT Broker {MQTT_BROKER}:{MQTT_PORT} via TLS...")
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
    except Exception as e:
        print(f"Connection failed: {e}")
        return

    client.loop_start()

    time.sleep(1.5)

    publish_discovery(client)
    time.sleep(0.5)
    client.publish(VERSION_TOPIC, VERSION, qos=0, retain=True)
    publish_apt_status(client, refresh_cache=True)
    publish_values(client)
    publish_heartbeat(client)

    elapsed_since_poll = 0.0

    try:
        while True:
            try:
                time.sleep(TICK_INTERVAL)
                alarm_controller.tick()
                elapsed_since_poll += TICK_INTERVAL
                if elapsed_since_poll >= POLL_INTERVAL:
                    elapsed_since_poll = 0.0
                    publish_values(client)
                    publish_heartbeat(client)
            except Exception as e:
                print(f"Error in main loop: {e}")
    finally:
        alarm_controller.close()
        light_controller.close_all()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Witty Pi service stopped.")
