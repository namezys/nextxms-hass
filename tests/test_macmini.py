from app_fixture import FIXTURES, AppFixture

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


class MacminiTest(AppFixture):
    """Check the macmini7_1 sensor profile."""

    def test_generated_config(self):
        self.model.write_text("Macmini7,1\n")
        self.check_generated_config(FIXTURES / "macmini7_1")

    def test_macmini_provider(self):
        self.model.write_text("Macmini7,1\n")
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
        for parameters, (_, _, value) in data.items():
            with self.subTest(parameters=parameters):
                self.assertEqual(
                    float(self.query(SNAPSHOT, parameters)), value
                )
        self.assertEqual(self.query(SNAPSHOT, "apple-smc,TC0D"), "")
        table = self.query(SNAPSHOT).splitlines()
        self.assertEqual(table[0], "PARAMETERS|KIND|LABEL")
        self.assertCountEqual(
            table[1:],
            [
                f"{key}|{kind}|{label}"
                for key, (kind, label, _) in data.items()
            ],
        )

    def test_model_mismatch_keeps_main_agent(self):
        self.model.write_text("Macmini8,1\n")
        result = self.start(sensor_profile="macmini7_1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("requires model Macmini7,1", result.stderr)
        config = (self.runtime / "nxagentd.conf").read_text()
        self.assertNotIn("ExternalDataProvider", config)
