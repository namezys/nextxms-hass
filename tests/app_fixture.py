import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
