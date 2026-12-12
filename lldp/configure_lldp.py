import json
import logging
import re
import socket
from ipaddress import ip_address
from pathlib import Path

OPTIONS = Path("/data/options.json")
CONFIG = Path("/run/lldpd.conf")
LOGGER = logging.getLogger(__name__)


def render_config(options: dict[str, str | None]) -> str:
    """Build the commands that lldpcli reads before transmission starts."""
    if not isinstance(options, dict) or not all(
        isinstance(item, str) and (not item or item.isprintable())
        for key, item in options.items()
        if item is not None
        or key not in {"interfaces", "system_name", "management_address"}
    ):
        raise ValueError("Enter each LLDP option as text on one line.")

    mode = options.get("mode", "tx-only")
    if mode not in {"tx-only", "rx-only", "rx-and-tx"}:
        raise ValueError("Select a valid LLDP mode.")

    name = options.get("system_name") or socket.gethostname()
    description = options.get("system_description", "Home Assistant OS")
    if not description or not description.strip():
        raise ValueError("Enter a system description.")

    lines = [
        f"configure lldp status {mode}",
        f"configure system hostname {json.dumps(name, ensure_ascii=False)}",
        "configure system description "
        + json.dumps(description, ensure_ascii=False),
    ]
    interfaces = options.get("interfaces")
    if interfaces:
        patterns = [item.strip() for item in interfaces.split(",")]
        if not all(
            re.fullmatch(r"!{0,2}[\w.*?:\[\]-]+", item) for item in patterns
        ):
            raise ValueError("Enter comma-separated interface patterns.")
        lines.append(
            "configure system interface pattern " + ",".join(patterns)
        )
    address = options.get("management_address")
    if address:
        if "%" in address:
            raise ValueError("Enter an IP address without a zone ID.")
        lines.append(
            f"configure system ip management pattern {ip_address(address)}"
        )
    return "\n".join(lines) + "\n"


def configure() -> str:
    """Write the daemon configuration and return the startup log level."""
    options = json.loads(OPTIONS.read_text())
    config = render_config(options)
    level = options.get("log_level", "info")
    LOGGER.setLevel(
        logging.DEBUG if level in {"debug", "trace"} else logging.INFO
    )
    CONFIG.write_text(config)
    LOGGER.debug("%s\n%s", CONFIG, config)
    return level


if __name__ == "__main__":
    logging.basicConfig(format="%(levelname)s %(message)s")
    try:
        print(configure())
    except (OSError, ValueError) as error:
        LOGGER.critical("Cannot configure LLDP. %s", error)
        raise SystemExit(1) from error
