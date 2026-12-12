import json
import logging
import os
import re
import subprocess
from pathlib import Path

APP = Path(__file__).resolve().parent
OPTIONS = Path("/data/options.json")
RUNTIME = Path("/run/netxms")
DATA = Path("/data/netxms")
CUSTOM_BASE = Path("/config/base.conf")
CUSTOM_FILTER = Path("/config/sensors.jq")
HOST_MODEL = Path("/sys/class/dmi/id/product_name")
MAX_SECRET_LENGTH = 88
LOGGER = logging.getLogger(__name__)
LOG_LEVELS = {
    "trace": (logging.DEBUG, 9),
    "debug": (logging.DEBUG, 5),
    "info": (logging.INFO, 0),
    "notice": (logging.INFO, 0),
    "warning": (logging.WARNING, 0),
    "error": (logging.ERROR, 0),
    "fatal": (logging.CRITICAL, 0),
}

SENSOR_CONFIG = (
    "\n[ExternalDataProvider/sensors]\n"
    "Command=/usr/bin/sensors -j 2>/dev/null\n"
    "PollingInterval=10\n"
    "\n[ExternalDataProvider/sensors/Metrics]\n"
    'LMSensors.Value(*)=include "profile" {search:"/run/netxms"}; '
    'first(sensors | select(.parameters == "$1,$2") | .value)\n'
    "LMSensors.Value(*).dataType=float\n"
    "\n[ExternalTable/LMSensors.Sensors]\n"
    "Command=/usr/bin/sensors -j 2>/dev/null | /usr/bin/jq -r -L /run/netxms "
    "'include \"profile\"; discovery_table'\n"
    "InstanceColumns=PARAMETERS\n"
    "Separator=\\u124\n"
    "DefaultColumnDataType=string\n"
)


def core_config(options: dict[str, object], debug_level: int) -> str:
    """Render the connection and runtime settings for NetXMS."""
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
    if secret is None:
        secret = ""
    if (
        not isinstance(secret, str)
        or len(secret) > MAX_SECRET_LENGTH
        or any(char in secret for char in "\r\n\0")
    ):
        raise ValueError(
            f"Enter a shared secret of up to {MAX_SECRET_LENGTH} characters "
            "on one line."
        )

    lines = [
        "[Core]",
        f"Servers={','.join(servers)}",
        f"ListenAddress={address}",
        f"ListenPort={port}",
        f"DataDirectory={DATA}",
        "LogFile={stdout}",
        f"DebugLevel={debug_level}",
        f"ConfigIncludeDir={RUNTIME / 'conf.d'}",
        "RequireEncryption=yes",
        "EnableActions=no",
        f"RequireAuthentication={'yes' if secret else 'no'}",
    ]
    if secret:
        lines.append("SharedSecret='" + secret.replace("'", "''") + "'")
    return "\n".join(lines) + "\n"


def load_base_config(options: dict[str, object]) -> str:
    """Load the selected NetXMS configuration fragment."""
    source = options.get("base_config")
    if source is not None:
        if not isinstance(source, str):
            raise TypeError("Enter the base configuration as text.")
        return source

    try:
        return CUSTOM_BASE.read_text()
    except FileNotFoundError:
        return (APP / "base.conf").read_text()


def load_sensor_filter(options: dict[str, object]) -> str | None:
    """Get jq source from the selected profile."""
    match options.get("sensor_profile", "auto"):
        case "auto":
            return (APP / "profiles" / "auto.jq").read_text()
        case "macmini7_1":
            if HOST_MODEL.read_text().strip() != "Macmini7,1":
                raise ValueError(
                    "The sensor profile requires model Macmini7,1."
                )
            return (APP / "profiles" / "macmini7_1.jq").read_text()
        case "custom":
            source = options.get("sensor_filter")
            if source is None:
                return CUSTOM_FILTER.read_text()
            if not isinstance(source, str):
                raise TypeError("Enter the custom sensor filter as jq code.")
            return source if source.strip() else CUSTOM_FILTER.read_text()
        case "off":
            return None
        case _:
            raise ValueError("Select a valid sensor profile.")


def sensor_config(options: dict[str, object]) -> str:
    """Prepare a valid jq profile and register the NetXMS sensor metrics."""
    try:
        source = load_sensor_filter(options)
        if source is None:
            return ""
        if not source.strip():
            raise ValueError("The sensor filter is empty.")
        adapter = (APP / "discovery.jq").read_text()
        module = RUNTIME / "profile.jq"
        profile = f"def readings:\n{source}\n;\n{adapter}"
        module.write_text(profile)
        LOGGER.debug("%s\n%s", module, profile)
        result = subprocess.run(
            ["jq", "-L", str(RUNTIME), 'include "profile"; discovery_table'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode:
            LOGGER.debug("%s", result.stderr)
            raise ValueError("Check the jq sensor filter syntax.")
    except (
        OSError,
        TypeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as error:
        LOGGER.warning("Sensor collection is off. %s", error)
        return ""
    return SENSOR_CONFIG


def write_config():
    """Write the agent configuration from the Supervisor options."""
    options = json.loads(OPTIONS.read_text())
    if not isinstance(options, dict):
        raise TypeError("The App options must contain a JSON object.")
    level = options.get("log_level", "info")
    if not isinstance(level, str) or level not in LOG_LEVELS:
        raise ValueError("Select a valid log level.")
    python_level, debug_level = LOG_LEVELS[level]
    LOGGER.setLevel(python_level)
    config = core_config(options, debug_level)
    base_config = load_base_config(options)
    includes = RUNTIME / "conf.d"
    includes.mkdir(parents=True, exist_ok=True)
    (includes / "base.conf").write_text(base_config)
    DATA.mkdir(parents=True, exist_ok=True)
    config += sensor_config(options)
    config_path = RUNTIME / "nxagentd.conf"
    config_path.write_text(config)
    LOGGER.debug(
        "%s\n%s",
        config_path,
        re.sub(r"(?m)^SharedSecret=.*$", "SharedSecret=********", config),
    )


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(format="%(levelname)s %(message)s")
    try:
        write_config()
    except (OSError, TypeError, ValueError) as error:
        LOGGER.critical("Cannot configure the NetXMS agent. %s", error)
        raise SystemExit(1) from error
