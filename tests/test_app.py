import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "netxms_agent"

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
    """Check configuration generation and the sensor provider."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.runtime = self.root / "run"
        self.model = self.root / "model"
        self.options = self.root / "options.json"
        self.filter = self.root / "sensors.jq"
        self.model.write_text("Macmini7,1\n")
        source = (APP / "configure_agent.py").read_text()
        replacements = {
            "Path(__file__).resolve().parent": f"Path({str(APP)!r})",
            "/run/netxms": str(self.runtime),
            "/data/options.json": str(self.options),
            "/data/netxms": str(self.root / "data"),
            "/config/sensors.jq": str(self.filter),
            "/sys/class/dmi/id/product_name": str(self.model),
        }
        for first, second in replacements.items():
            source = source.replace(first, second)
        (self.root / "configure_agent.py").write_text(source)
        source = (APP / "collect-sensors.sh").read_text()
        source = source.replace(
            "runtime=/run/netxms", f'runtime="{self.runtime}"'
        )
        (self.root / "collect-sensors.sh").write_text(source)
        self.create_command("sensors", 'printf "%s\n" "$SNAPSHOT"')
        self.create_command("timeout", 'shift\nexec "$@"')

    def create_command(self, name: str, command: str):
        """Install a test command in the temporary command path."""
        executable = self.root / name
        executable.write_text("#!/bin/sh\n" + command + "\n")
        executable.chmod(0o700)

    def start(self, **options: object) -> subprocess.CompletedProcess[str]:
        """Generate the agent configuration from test options."""
        self.options.write_text(
            json.dumps({"servers": ["192.0.2.1"], **options})
        )
        return subprocess.run(
            [sys.executable, self.root / "configure_agent.py"],
            capture_output=True,
            text=True,
            check=False,
        )

    def collect(self, snapshot: dict[str, object]) -> list[str]:
        """Query the provider with one sensor snapshot."""
        result = subprocess.run(
            ["bash", self.root / "collect-sensors.sh"],
            env={
                **os.environ,
                "PATH": f"{self.root}:{os.environ['PATH']}",
                "SNAPSHOT": json.dumps(snapshot),
            },
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.splitlines()

    def test_connections(self):
        result = self.start(
            servers=["192.0.2.1", "2001:db8::1"], shared_secret="a'b#${value}"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        config = (self.runtime / "nxagentd.conf").read_text()
        self.assertIn("Servers=192.0.2.1,2001:db8::1\n", config)
        self.assertIn("ListenAddress=*\nListenPort=4700\n", config)
        self.assertIn("RequireAuthentication=yes\n", config)
        self.assertIn("SharedSecret='a''b#${value}'\n", config)
        self.assertNotEqual(self.start(servers=[]).returncode, 0)

    def test_macmini_provider(self):
        result = self.start(sensor_profile="macmini7_1")
        self.assertEqual(result.returncode, 0, result.stderr)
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
        self.assertCountEqual(
            self.collect(SNAPSHOT),
            [
                f"LMSensors.Value({key})={value}"
                for key, (_, _, value) in data.items()
            ],
        )
        table = (self.runtime / "sensor-table").read_text().splitlines()
        self.assertEqual(table[0], "PARAMETERS|KIND|LABEL")
        self.assertCountEqual(
            table[1:],
            [
                f"{key}|{kind}|{label}"
                for key, (kind, label, _) in data.items()
            ],
        )

    def test_auto_and_no_sensors(self):
        self.assertEqual(self.start().returncode, 0)
        self.assertIn(
            "LMSensors.Value(coretemp-isa-0000,temp4_input)=99",
            self.collect(SNAPSHOT),
        )
        self.assertEqual(self.collect({}), [])
        self.assertEqual(
            (self.runtime / "sensor-table").read_text(),
            "PARAMETERS|KIND|LABEL\n",
        )

    def test_custom_prefers_inline_and_supports_mean(self):
        self.filter.write_text("[]")
        result = self.start(
            sensor_profile="custom",
            sensor_filter="""
                [."coretemp-isa-0000" | to_entries[]
                 | select(.key | startswith("Core "))
                 | .value[] | numbers] as $cores
                | [{parameters:"cpu,mean", kind:"Temperature",
                    label:"Mean core temperature", value:($cores|add/length)}]
            """,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.collect(SNAPSHOT), ["LMSensors.Value(cpu,mean)=48.25"]
        )
        self.assertEqual(self.start(sensor_profile="custom").returncode, 0)
        self.assertEqual(self.collect(SNAPSHOT), [])

    def test_disabled_profiles_keep_main_agent(self):
        self.model.write_text("Macmini8,1\n")
        for options in (
            {"sensor_profile": "custom"},
            {"sensor_profile": "custom", "sensor_filter": "["},
            {"sensor_profile": "macmini7_1"},
            {"sensor_profile": "off"},
        ):
            with self.subTest(options=options):
                result = self.start(**options)
                self.assertEqual(result.returncode, 0, result.stderr)
                config = (self.runtime / "nxagentd.conf").read_text()
                self.assertNotIn("ExternalMetricProvider", config)

    def test_jq_runtime_error_clears_previous_table(self):
        result = self.start(
            sensor_profile="custom",
            sensor_filter="""
                if has("coretemp-isa-0000") then
                  [{parameters:"cpu,temp", kind:"Temperature",
                    label:"CPU temperature", value:49}]
                else error("No CPU readings")
                end
            """,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.collect(SNAPSHOT), ["LMSensors.Value(cpu,temp)=49"]
        )
        self.assertEqual(self.collect({}), [])
        self.assertEqual(
            (self.runtime / "sensor-table").read_text(),
            "PARAMETERS|KIND|LABEL\n",
        )
