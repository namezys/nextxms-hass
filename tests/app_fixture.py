import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from configparser import ConfigParser
from pathlib import Path

FIXTURES = Path(__file__).with_name("fixtures")
APP = Path(__file__).resolve().parents[1] / "netxms_agent"


class AppFixture(unittest.TestCase):
    """Run the config generator and sensor provider with test paths."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.runtime = self.root / "run"
        self.model = self.root / "model"
        self.options = self.root / "options.json"
        self.base = self.root / "base.conf"
        self.filter = self.root / "sensors.jq"
        source = (APP / "configure_agent.py").read_text()
        replacements = {
            "Path(__file__).resolve().parent": f"Path({str(APP)!r})",
            "/run/netxms": str(self.runtime),
            "/data/options.json": str(self.options),
            "/data/netxms": str(self.root / "data"),
            "/config/base.conf": str(self.base),
            "/config/sensors.jq": str(self.filter),
            "/sys/class/dmi/id/product_name": str(self.model),
        }
        for first, second in replacements.items():
            source = source.replace(first, second)
        (self.root / "configure_agent.py").write_text(source)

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

    def check_generated_config(self, fixtures: Path):
        """Compare the complete agent configuration with the expected file."""
        options = json.loads((fixtures / "options.json").read_text())
        result = self.start(**options)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = (fixtures / "expected_nxagentd.conf").read_text()
        expected = expected.replace("/run/netxms", str(self.runtime))
        expected = expected.replace("/data/netxms", str(self.root / "data"))
        actual = (self.runtime / "nxagentd.conf").read_text()
        self.assertMultiLineEqual(actual, expected)

    def query(self, snapshot: dict[str, object], parameters: str = "") -> str:
        """Run the generated discovery or metric query on a snapshot."""
        config = ConfigParser(interpolation=None)
        config.read(self.runtime / "nxagentd.conf")
        if parameters:
            chip, feature = parameters.split(",")
            metrics = config["ExternalDataProvider/sensors/Metrics"]
            query = metrics["LMSensors.Value(*)"]
            query = query.replace("$1", chip).replace("$2", feature)
            command = ["jq", "-c", query]
        else:
            table = config["ExternalTable/HomeLab.Hardware.Sensors"]
            pipeline = shlex.split(table["Command"])
            first = pipeline.index("|") + 1
            command = pipeline[first:]
        return subprocess.check_output(
            command, input=json.dumps(snapshot), text=True
        )
