import json
import logging
import os
import re
import subprocess
from pathlib import Path

from sensors import TABLE_HEADER, Profile, filter_command, validate_profile

LOGGER = logging.getLogger(__name__)
APP = Path(__file__).resolve().parent
RUNTIME = Path("/run/netxms")
CUSTOM_FILE = Path("/config/sensors.json")
CUSTOM_FILTER = Path("/config/sensors.jq")
MODEL_FILE = Path("/sys/class/dmi/id/product_name")
OPTIONS_FILE = Path("/data/options.json")
AGENT = "/usr/bin/nxagentd"
SENSOR_INTERVAL = 10
MAX_SECRET_LENGTH = 88

SENSOR_CONFIG = (
    "[Core]\nExternalMetricProvider=/usr/bin/python3 "
    "/usr/local/libexec/netxms/sensors.py:{interval}\n"
    """\

[ExternalTable/HomeLab.Hardware.Sensors]
Command=/usr/bin/cat /run/netxms/sensor-table
InstanceColumns=PARAMETERS
Separator=\\u124
DefaultColumnDataType=string
"""
)


def select_profile(options: dict[str, object]) -> Profile | None:
    """Load the selected profile. Use None for automatic discovery."""
    match options["sensor_profile"]:
        case "auto" | "custom_jq":
            return None
        case "macmini7_1":
            source = (APP / "profiles" / "macmini7_1.json").read_text()
        case "custom":
            source = options.get("sensor_config") or ""
            if not isinstance(source, str):
                raise TypeError(
                    "The custom sensor configuration must contain JSON text."
                )
            if not source.strip():
                source = CUSTOM_FILE.read_text()
        case _:
            raise ValueError("Select a valid sensor profile.")
    profile = validate_profile(json.loads(source))
    model = profile.get("model")
    if model is not None and MODEL_FILE.read_text().strip() != model:
        raise ValueError("The sensor profile does not match the host model.")
    return profile


def agent_config(options: dict[str, object]) -> str:
    """Render the network and runtime settings for direct agent connections."""
    servers = options.get("servers")
    if (
        not isinstance(servers, list)
        or not servers
        or not all(
            isinstance(item, str)
            and re.fullmatch(r"[a-zA-Z0-9_.:/%\-]+", item)
            for item in servers
        )
    ):
        raise ValueError("Enter at least one valid NetXMS server address.")
    address = options.get("listen_address", "*")
    if not isinstance(address, str) or not re.fullmatch(
        r"[a-zA-Z0-9_.:,%*\-]+", address
    ):
        raise ValueError("Enter a valid listen address.")
    port = options.get("listen_port", 4700)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Enter a listen port from 1 to 65535.")
    secret = options.get("shared_secret", "")
    if not isinstance(secret, str) or any(char in secret for char in "\r\n\0"):
        raise ValueError("Enter a shared secret on one line.")
    if len(secret) > MAX_SECRET_LENGTH:
        raise ValueError(f"Use at most {MAX_SECRET_LENGTH} secret characters.")
    lines = [
        "[Core]",
        f"Servers={','.join(servers)}",
        f"ListenAddress={address}",
        f"ListenPort={port}",
        "DataDirectory=/data/netxms",
        "LogFile={stdout}",
        "ConfigIncludeDir=/etc/netxms-haos",
        "RequireEncryption=yes",
        "EnableActions=no",
        f"RequireAuthentication={'yes' if secret else 'no'}",
    ]
    if secret:
        lines.append("SharedSecret='" + secret.replace("'", "''") + "'")
    return "\n".join(lines) + "\n"


def configure_sensors(options: dict[str, object]) -> str:
    """Configure sensor metrics when the selected profile is ready."""
    mode = options.get("sensor_profile", "auto")
    if mode == "off":
        return ""
    try:
        profile = select_profile({**options, "sensor_profile": mode})
        filter_source = (APP / "sensors.jq").read_text()
        if mode == "custom_jq":
            filter_source = options.get("sensor_filter") or ""
            if not isinstance(filter_source, str):
                raise TypeError(
                    "The custom sensor filter must contain jq code."
                )
            if not filter_source.strip():
                filter_source = CUSTOM_FILTER.read_text()
            if not filter_source.strip():
                raise ValueError("The custom sensor filter is empty.")
        (RUNTIME / "sensor-profile.json").write_text(json.dumps(profile))
        (RUNTIME / "sensor-filter.jq").write_text(filter_source)
        result = subprocess.run(
            filter_command(RUNTIME),
            input="",
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        if result.returncode:
            raise ValueError(
                f"Invalid jq sensor filter. {result.stderr.strip()}"
            )
    except (
        OSError,
        TypeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as error:
        LOGGER.warning("Sensor collection is off. %s", error)
        return ""
    (RUNTIME / "sensor-table").write_text(TABLE_HEADER)
    LOGGER.info("Sensor profile %s is active.", mode)
    return SENSOR_CONFIG.format(interval=SENSOR_INTERVAL)


def main():
    """Prepare the private runtime files and start the foreground agent."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    os.umask(0o077)
    try:
        options = json.loads(OPTIONS_FILE.read_text())
        if not isinstance(options, dict):
            raise TypeError("The App options must contain a JSON object.")
        config = agent_config(options)
        RUNTIME.mkdir(exist_ok=True)
        Path("/data/netxms").mkdir(exist_ok=True)
        config_file = RUNTIME / "nxagentd.conf"
        config_file.write_text(config + configure_sensors(options))
        os.execv(AGENT, [AGENT, "-c", str(config_file), "-f"])
    except (OSError, TypeError, ValueError) as error:
        LOGGER.error("Cannot start the NetXMS agent. %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
