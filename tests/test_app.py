import json
from pathlib import Path

from app_fixture import AppFixture

FIXTURES = Path(__file__).with_name("fixtures")
SNAPSHOT = {
    "coretemp-isa-0000": {
        "Adapter": "ISA adapter",
        "Package id 0": {"temp1_input": 49, "temp1_crit": 100},
        "Core 0": {"temp2_input": 48.5},
        "Core 1": {"temp3_input": 48},
        "Other": {"temp4_input": 99},
    },
}


class AppTest(AppFixture):
    """Check configuration generation and generic sensor collection."""

    def test_generated_config(self):
        options = json.loads((FIXTURES / "options.json").read_text())
        result = self.start(**options)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = (FIXTURES / "expected_nxagentd.conf").read_text()
        expected = expected.replace("/run/netxms", str(self.runtime))
        expected = expected.replace("/data/netxms", str(self.root / "data"))
        actual = (self.runtime / "nxagentd.conf").read_text()
        self.assertMultiLineEqual(actual, expected)

    def test_empty_server_list_fails(self):
        self.assertNotEqual(self.start(servers=[]).returncode, 0)

    def test_base_config_sources(self):
        include = self.runtime / "conf.d" / "base.conf"
        file_config = "[Core]\nDebugLevel=3\n"
        inline_config = "[Core]\nDebugLevel=4\n"
        for options, expected in (
            ({}, ""),
            ({"base_config": inline_config}, inline_config),
        ):
            with self.subTest(options=options):
                result = self.start(sensor_profile="off", **options)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(include.read_text(), expected)
        self.base.write_text(file_config)
        self.assertEqual(self.start(sensor_profile="off").returncode, 0)
        self.assertEqual(include.read_text(), file_config)
        result = self.start(sensor_profile="off", base_config=inline_config)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(include.read_text(), inline_config)
        self.assertEqual(self.start(base_config="").returncode, 0)
        self.assertEqual(include.read_text(), "")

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
        for options in (
            {"sensor_profile": "custom"},
            {"sensor_profile": "custom", "sensor_filter": "["},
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
