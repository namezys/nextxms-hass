import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import sensors
import start

SNAPSHOT = {
    "applesmc-isa-0300": {
        "TA0P": {"temp1_input": 37.25},
        "TA1P": {"temp2_input": 40.5},
        "TA2P": {"temp3_input": -127},
        "TA0p": {"temp4_input": 95},
        "TC0D": {"temp5_input": 0},
        "TC0P": {"temp6_input": 51.5},
        "Tm0p": {"temp7_input": 36},
        "TM0p": {"temp8_input": 38},
        "TM0P": {"temp9_input": 39},
        "TS0V": {"temp10_input": 48},
        "Exhaust  ": {"fan1_input": 0, "fan1_max": 5500},
    },
    "coretemp-isa-0000": {
        "Adapter": "ISA adapter",
        "Package id 0": {"temp1_input": 49, "temp1_crit": 100},
        "Core 0": {"temp2_input": 48.5},
        "Core 1": {"temp3_input": 48},
        "Other": {"temp4_input": 99},
    },
}


class AppTest(unittest.TestCase):
    """Check configuration and NetXMS sensor output."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runtime = Path(directory.name)
        self.model = self.runtime / "model"
        self.custom = self.runtime / "sensors.json"
        self.model.write_text("Macmini7,1\n")
        self.enterContext(patch.object(start, "RUNTIME", self.runtime))
        self.enterContext(patch.object(start, "MODEL_FILE", self.model))
        self.enterContext(patch.object(start, "CUSTOM_FILE", self.custom))
        self.enterContext(patch.object(sensors, "RUNTIME", self.runtime))

    def test_connections(self):
        options = {
            "servers": ["192.0.2.1", "2001:db8::1"],
            "shared_secret": "a'b#${value}",
        }
        config = start.agent_config(options)
        self.assertIn("Servers=192.0.2.1,2001:db8::1\n", config)
        self.assertIn("ListenAddress=*\nListenPort=4700\n", config)
        self.assertIn("RequireAuthentication=yes\n", config)
        self.assertIn("SharedSecret='a''b#${value}'\n", config)
        with self.assertRaises(ValueError):
            start.agent_config({"servers": []})

    def test_custom_source(self):
        self.custom.write_text('{"model":"Macmini7,1","sensors":[]}')
        config = '{"sensors":[]}'
        multiline = '{\n  "sensors": []\n}'
        for value in (config, multiline):
            options = {"sensor_profile": "custom", "sensor_config": value}
            self.assertEqual(start.select_profile(options), {"sensors": []})
        options = {"sensor_profile": "custom", "sensor_config": " "}
        self.assertEqual(start.select_profile(options)["model"], "Macmini7,1")
        self.assertIsNone(start.select_profile({"sensor_profile": "auto"}))
        self.assertEqual(
            start.configure_sensors({"sensor_profile": "off"}), ""
        )

    def test_invalid_profiles_disable_sensors(self):
        self.model.write_text("Macmini8,1\n")
        for options in (
            {"sensor_profile": "custom"},
            {"sensor_profile": "custom", "sensor_config": "bad JSON"},
            {"sensor_profile": "custom", "sensor_config": "{}"},
            {"sensor_profile": "macmini7_1"},
        ):
            with (
                self.subTest(options=options),
                self.assertLogs(level="WARNING"),
            ):
                self.assertEqual(start.configure_sensors(options), "")

    def test_macmini_provider(self):
        config = start.configure_sensors({"sensor_profile": "macmini7_1"})
        self.assertIn("sensors.py:10", config)
        data = {
            "apple-smc,ambient": ("Temperature", "Enclosure ambient", 40.5),
            "apple-smc,logic-board": (
                "Temperature",
                "Logic board proximity",
                36,
            ),
            "apple-smc,memory-proximity": (
                "Temperature",
                "Memory proximity",
                39,
            ),
            "apple-smc,TC0P": ("Temperature", "CPU proximity", 51.5),
            "applesmc-isa-0300,Exhaust": ("FanSpeed", "Exhaust", 0),
            "coretemp-isa-0000,Package id 0": (
                "Temperature",
                "CPU package",
                49,
            ),
            "coretemp-isa-0000,Core 0": ("Temperature", "CPU core 0", 48.5),
            "coretemp-isa-0000,Core 1": ("Temperature", "CPU core 1", 48),
        }
        output = io.StringIO()
        with (
            patch.object(sensors, "read_snapshot", return_value=SNAPSHOT),
            redirect_stdout(output),
        ):
            sensors.main()
        table = (self.runtime / "sensor-table").read_text().splitlines()
        self.assertEqual(table[0], "PARAMETERS|KIND|LABEL")
        self.assertCountEqual(
            table[1:],
            [
                f"{key}|{kind}|{label}"
                for key, (kind, label, _) in data.items()
            ],
        )
        self.assertCountEqual(
            output.getvalue().splitlines(),
            [
                f"LMSensors.Value({key})={value}"
                for key, (_, _, value) in data.items()
            ],
        )

    def test_auto_and_no_sensors(self):
        start.configure_sensors({"sensor_profile": "auto"})
        rows = list(sensors.sensor_rows(SNAPSHOT, None))
        self.assertIn(
            (
                "coretemp-isa-0000,temp4_input",
                "Temperature",
                "coretemp-isa-0000 Other",
                99,
            ),
            rows,
        )
        with patch.object(sensors.subprocess, "run") as run:
            run.side_effect = subprocess.TimeoutExpired("sensors", 5)
            with redirect_stdout(io.StringIO()) as output:
                sensors.main()
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(
            (self.runtime / "sensor-table").read_text(), sensors.TABLE_HEADER
        )
