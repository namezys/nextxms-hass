from app_fixture import FIXTURES, AppFixture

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
        self.check_generated_config(FIXTURES)

    def test_debug_log_shows_generated_files(self):
        options = {
            "shared_secret": "example'password",
            "base_config": "[Core]\nSharedSecret=private-value\n",
            "sensor_profile": "custom",
            "sensor_filter": "[]",
        }
        default = self.start(**options)
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertNotIn("[Core]", default.stderr)
        self.assertNotIn("def readings:", default.stderr)

        for level, depth in (("debug", 5), ("trace", 9)):
            with self.subTest(level=level):
                result = self.start(log_level=level, **options)
                self.assertEqual(result.returncode, 0, result.stderr)
                profile = (self.runtime / "profile.jq").read_text()
                config = (self.runtime / "nxagentd.conf").read_text()
                self.assertIn(f"DebugLevel={depth}\n", config)
                self.assertIn(profile, result.stderr)
                masked = config.replace("'example''password'", "********")
                self.assertIn(masked, result.stderr)
                self.assertNotIn("password", result.stderr)
                self.assertNotIn("private-value", result.stderr)

        disabled = self.start(log_level="debug", sensor_profile="off")
        self.assertEqual(disabled.returncode, 0, disabled.stderr)
        self.assertIn("[Core]", disabled.stderr)
        self.assertNotIn("def readings:", disabled.stderr)

    def test_debug_log_shows_invalid_profile(self):
        for level in ("debug", "trace"):
            with self.subTest(level=level):
                result = self.start(
                    log_level=level, sensor_profile="custom", sensor_filter="["
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                profile = (self.runtime / "profile.jq").read_text()
                self.assertIn(profile, result.stderr)
                self.assertIn("syntax error", result.stderr)
                config = (self.runtime / "nxagentd.conf").read_text()
                self.assertNotIn("ExternalDataProvider", config)

    def test_regular_log_levels(self):
        for level in ("info", "notice", "warning", "error", "fatal"):
            with self.subTest(level=level):
                result = self.start(
                    log_level=level, sensor_profile="custom", sensor_filter="["
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                config = (self.runtime / "nxagentd.conf").read_text()
                self.assertIn("DebugLevel=0\n", config)
                self.assertNotIn("def readings:", result.stderr)
                self.assertNotIn("syntax error", result.stderr)
                self.assertNotIn("[Core]", result.stderr)
                if level in {"error", "fatal"}:
                    self.assertEqual(result.stderr, "")
                else:
                    self.assertIn("WARNING", result.stderr)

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
        key = "coretemp-isa-0000,temp4_input"
        self.assertEqual(self.query(SNAPSHOT, key), "99\n")
        self.assertIn(f"{key}|Temperature|", self.query(SNAPSHOT))
        self.assertEqual(self.query({}, key), "")
        self.assertEqual(self.query({}), "PARAMETERS|KIND|LABEL\n")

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
        self.assertEqual(self.query(SNAPSHOT, "cpu,mean"), "48.25\n")
        self.assertEqual(self.start(sensor_profile="custom").returncode, 0)
        self.assertEqual(self.query(SNAPSHOT, "cpu,mean"), "")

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
                self.assertNotIn("ExternalDataProvider", config)

    def test_jq_runtime_error_returns_no_rows(self):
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
        self.assertEqual(self.query(SNAPSHOT, "cpu,temp"), "49\n")
        self.assertEqual(self.query({}, "cpu,temp"), "")
        self.assertEqual(self.query({}), "PARAMETERS|KIND|LABEL\n")
