#!/usr/bin/env python3
"""
ARGUS - Alarm Controller Regression Tests

Tests the acknowledgement logic without GPIO hardware,
MQTT connections or importing the complete application.
"""

import ast
import threading
import time
import unittest

from enum import Enum
from pathlib import Path
from unittest.mock import Mock


SOURCE = (
    Path(__file__).resolve().parents[1]
    / "power-management"
    / "wittypi"
    / "wittyPi_mqtt.py"
)


def load_test_methods():
    """Extract the original alarm methods from the source."""

    tree = ast.parse(SOURCE.read_text())

    alarm_class = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef)
        and node.name == "LocalAlarmController"
    )

    alarm_state = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef)
        and node.name == "AlarmState"
    )

    names = {
        "acknowledge_or_disarm",
        "publish_alarm_state",
    }

    methods = [
        node for node in alarm_class.body
        if isinstance(node, ast.FunctionDef)
        and node.name in names
    ]

    if len(methods) != len(names):
        raise RuntimeError("Required alarm methods not found")

    namespace = {
        "Enum": Enum,
        "time": time,
        "alarm_lock": threading.Lock(),
        "ALARM_STATE_TOPIC": "test/alarm/state",
        "ALARM_SIREN_STATE_TOPIC": "test/alarm/siren/state",
        "ALARM_LOOP_STATE_TOPIC": "test/alarm/loop/state",
        "ALARM_BUTTON_STATE_TOPIC": "test/alarm/button/state",
        "ALARM_GRACE_ACTIVE_TOPIC": "test/alarm/grace/active",
        "ALARM_PANEL_COMMAND_TOPIC": "test/alarm/panel/command",
    }

    module = ast.Module(
        body=[alarm_state, *methods],
        type_ignores=[],
    )

    exec(
        compile(module, str(SOURCE), "exec"),
        namespace,
    )

    controller = type(
        "TestAlarmController",
        (),
        {name: namespace[name] for name in names},
    )

    return controller, namespace["AlarmState"], namespace["alarm_lock"]


class AlarmControllerTests(unittest.TestCase):

    def setUp(self):
        controller, self.states, self.lock = load_test_methods()

        self.alarm = controller()
        self.alarm.state = self.states.INTRUSION
        self.alarm.fire_active = False
        self.alarm.siren_on = True
        self.alarm.entry_deadline = 100.0
        self.alarm.grace_until = time.monotonic() + 30.0
        self.alarm.panel_state = "armed_away"
        self.alarm.intrusion_latched = True
        self.alarm.loop_intact = True
        self.alarm.button_closed = True
        self.alarm._last_published_signature = None
        self.alarm._mqtt_client = Mock()

        def set_siren(active, now):
            self.alarm.siren_on = active

        self.alarm._set_siren = Mock(side_effect=set_siren)

    def acknowledge_with_timeout(self):
        """Detect deadlocks without blocking the test process."""

        errors = []

        def worker():
            try:
                self.alarm.acknowledge_or_disarm()
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(
            target=worker,
            daemon=True,
        )

        thread.start()
        thread.join(timeout=2.0)

        self.assertFalse(
            thread.is_alive(),
            "Deadlock detected during alarm acknowledgement",
        )

        if errors:
            raise errors[0]

        self.assertFalse(
            self.lock.locked(),
            "Alarm lock was not released",
        )

    def test_intrusion_acknowledgement(self):
        self.acknowledge_with_timeout()

        self.assertEqual(self.alarm.state, self.states.IDLE)
        self.assertFalse(self.alarm.siren_on)
        self.assertEqual(self.alarm.entry_deadline, 0.0)
        self.assertEqual(self.alarm.grace_until, 0.0)
        self.assertFalse(self.alarm.intrusion_latched)
        self.assertEqual(self.alarm.panel_state, "disarmed")
        self.alarm._set_siren.assert_called_once()

        self.assertEqual(
            self.alarm._mqtt_client.publish.call_count, 6
        )

        self.alarm._mqtt_client.publish.assert_called_with(
            "test/alarm/panel/command",
            "DISARM",
            qos=1,
            retain=False,
        )

    def test_active_fire_acknowledgement(self):
        self.alarm.state = self.states.FIRE
        self.alarm.fire_active = True

        self.acknowledge_with_timeout()

        self.assertEqual(self.alarm.state, self.states.FIRE)
        self.assertTrue(self.alarm.siren_on)
        self.assertEqual(self.alarm.panel_state, "armed_away")
        self.alarm._set_siren.assert_not_called()

        self.assertEqual(
            self.alarm._mqtt_client.publish.call_count, 5
        )

        topics = [
            call.args[0]
            for call in self.alarm._mqtt_client.publish.call_args_list
        ]

        self.assertNotIn("test/alarm/panel/command", topics)

    def test_acknowledgement_without_mqtt(self):
        self.alarm._mqtt_client = None

        self.acknowledge_with_timeout()

        self.assertEqual(self.alarm.state, self.states.IDLE)
        self.assertFalse(self.alarm.siren_on)
        self.assertEqual(self.alarm.panel_state, "disarmed")

    def test_entry_delay_acknowledgement(self):
        self.alarm.state = self.states.ENTRY_DELAY
        self.alarm.siren_on = False

        self.acknowledge_with_timeout()

        self.assertEqual(self.alarm.state, self.states.IDLE)
        self.assertFalse(self.alarm.siren_on)
        self.assertEqual(self.alarm.entry_deadline, 0.0)
        self.assertEqual(self.alarm.panel_state, "disarmed")

        self.alarm._mqtt_client.publish.assert_called_with(
            "test/alarm/panel/command",
            "DISARM",
            qos=1,
            retain=False,
        )

    def test_active_fire_without_mqtt(self):
        self.alarm._mqtt_client = None
        self.alarm.state = self.states.FIRE
        self.alarm.fire_active = True

        self.acknowledge_with_timeout()

        self.assertEqual(self.alarm.state, self.states.FIRE)
        self.assertTrue(self.alarm.siren_on)
        self.assertEqual(self.alarm.panel_state, "armed_away")
        self.alarm._set_siren.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
