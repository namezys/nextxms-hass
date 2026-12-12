import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lldp.configure_lldp import render_config

APP = Path(__file__).resolve().parents[1] / "lldp"
FIXTURES = Path(__file__).with_name("fixtures") / "lldp"


class LldpTest(unittest.TestCase):
    """Check the LLDP configuration and startup without network access."""

    def test_default_config(self):
        expected = (FIXTURES / "expected_lldpd.conf").read_text()
        with patch("socket.gethostname", return_value="homeassistant"):
            self.assertMultiLineEqual(render_config({}), expected)

    def test_custom_config(self):
        actual = render_config(
            {
                "interfaces": "en*, !enp2s0",
                "system_name": "ha-office",
                "system_description": 'Office "HA" #1',
                "management_address": "192.0.2.10",
                "mode": "rx-and-tx",
            }
        )
        self.assertMultiLineEqual(
            actual,
            "configure lldp status rx-and-tx\n"
            'configure system hostname "ha-office"\n'
            'configure system description "Office \\"HA\\" #1"\n'
            "configure system interface pattern en*,!enp2s0\n"
            "configure system ip management pattern 192.0.2.10\n",
        )

    def test_receive_only(self):
        config = render_config(
            {
                "mode": "rx-only",
                "interfaces": None,
                "management_address": "2001:db8::1",
            }
        )
        self.assertIn("configure lldp status rx-only\n", config)
        self.assertNotIn("interface pattern", config)
        self.assertIn(
            "configure system ip management pattern 2001:db8::1", config
        )

    def test_invalid_options(self):
        for options in (
            {"mode": "invalid"},
            {"interfaces": "eth0,,eth1"},
            {"management_address": "localhost"},
            {"system_description": "first\nsecond"},
            {"system_name": "host\0name"},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                render_config(options)

    def test_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            options = root / "options.json"
            config = root / "lldpd.conf"
            generator = root / "configure_lldp.py"
            source = (APP / generator.name).read_text()
            source = source.replace("/data/options.json", str(options))
            generator.write_text(
                source.replace("/run/lldpd.conf", str(config))
            )

            daemon = root / "daemon.sh"
            daemon.write_text(
                'echo "$@"\n'
                'echo "2026-01-01T12:00:00 [WARN/main] test" >&2\n'
                'echo "2026-01-01T12:00:00 [ ERR/main] test" >&2\n'
                'echo "2026-01-01T12:00:00 [CRIT/main] test" >&2\n'
            )
            script = (APP / "start.sh").read_text()
            script = script.replace(
                "/usr/bin/python3 /usr/local/libexec/lldp/configure_lldp.py",
                shlex.join([sys.executable, "-B", str(generator)]),
            ).replace("/usr/sbin/lldpd", shlex.join(["bash", str(daemon)]))

            for level, flags in (
                ("trace", "-dddd"),
                ("debug", "-dddd"),
                ("info", "-ddd"),
                ("notice", "-ddd"),
                ("warning", "-dd"),
                ("error", "-dd"),
                ("fatal", "-dd"),
            ):
                with self.subTest(level=level):
                    options.write_text(json.dumps({"log_level": level}))
                    result = subprocess.run(
                        ["bash", "-c", script],
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    self.assertEqual(
                        result.stdout, f"{flags} -O /run/lldpd.conf\n"
                    )
                    self.assertEqual(
                        config.read_text() in result.stderr,
                        level in {"trace", "debug"},
                    )
                    self.assertEqual(
                        "[WARN/main]" in result.stderr,
                        level not in {"error", "fatal"},
                    )
                    self.assertIn("[CRIT/main]", result.stderr)
                    self.assertEqual(
                        "[ ERR/main]" in result.stderr, level != "fatal"
                    )
