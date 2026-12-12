import json
import logging
import math
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import NotRequired, TypedDict

RUNTIME = Path("/run/netxms")
TABLE_HEADER = "PARAMETERS|KIND|LABEL\n"
LOGGER = logging.getLogger(__name__)
KINDS = {"Temperature", "FanSpeed"}
JQ = "/usr/bin/jq"


class Source(TypedDict):
    """Identify a feature in the sensors output."""

    chip: str
    feature: str


class Sensor(TypedDict):
    """Identify a metric and the sources that can supply its value."""

    chip: str
    id: str
    kind: str
    label: str
    sources: list[Source]
    positive_only: NotRequired[bool]


class Profile(TypedDict):
    """Define the sensor set and its optional hardware model."""

    model: NotRequired[str]
    sensors: list[Sensor]


def is_text(value: object, reserved: str = "") -> bool:
    """Check that text can appear in a metric or discovery row."""
    return (
        isinstance(value, str)
        and bool(value.strip())
        and not any(
            char in reserved or not char.isprintable() for char in value
        )
    )


def validate_profile(profile: object) -> Profile:
    """Check the profile before the agent starts sensor collection."""
    if not isinstance(profile, dict) or not isinstance(
        profile.get("sensors"), list
    ):
        raise TypeError("The sensor profile must contain a sensors list.")
    if "model" in profile and not is_text(profile["model"]):
        raise ValueError("The sensor profile model must contain text.")
    identifiers = set()
    for idx, item in enumerate(profile["sensors"], 1):
        if not isinstance(item, dict) or not (
            is_text(item.get("chip"), ",()|=")
            and is_text(item.get("id"), ",()|=")
            and is_text(item.get("label"), "|")
            and item.get("kind") in ("Temperature", "FanSpeed")
            and isinstance(item.get("positive_only", False), bool)
        ):
            raise ValueError(
                f"Sensor #{idx} must have a valid ID, chip, label, and kind."
            )
        sources = item.get("sources")
        if (
            not isinstance(sources, list)
            or not sources
            or not all(
                isinstance(source, dict)
                and is_text(source.get("chip"))
                and is_text(source.get("feature"))
                for source in sources
            )
        ):
            raise ValueError(
                f"Sensor #{idx} must have at least one valid source."
            )
        identifier = (item["chip"], item["id"])
        if identifier in identifiers:
            raise ValueError(
                f"Sensor #{idx} has a duplicate metric identifier."
            )
        identifiers.add(identifier)
    return profile


def filter_command(runtime: Path) -> list[str]:
    """Build the command for the active jq filter."""
    return [
        JQ,
        "-c",
        "-L",
        str(runtime),
        "--slurpfile",
        "profile",
        str(runtime / "sensor-profile.json"),
        "-f",
        str(runtime / "sensor-filter.jq"),
    ]


def sensor_rows(
    snapshot: dict[str, object],
) -> Iterator[tuple[str, str, str, int | float]]:
    """Use one filter result for metric values and discovery rows."""
    try:
        result = subprocess.run(
            filter_command(RUNTIME),
            input=json.dumps(snapshot),
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        if result.returncode:
            LOGGER.warning(
                "The sensor filter failed. %s", result.stderr.strip()
            )
            return
        rows = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        LOGGER.warning("Cannot read the sensor filter result. %s", error)
        return
    if not isinstance(rows, list):
        LOGGER.warning("The sensor filter must return a JSON array.")
        return
    identifiers = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        parameters = item.get("parameters")
        kind = item.get("kind")
        label = item.get("label")
        value = item.get("value")
        if (
            not isinstance(parameters, str)
            or parameters.count(",") != 1
            or not all(is_text(part, "()|=") for part in parameters.split(","))
            or parameters in identifiers
            or not isinstance(kind, str)
            or kind not in KINDS
            or not is_text(label, "|")
            or type(value) not in (int, float)
            or (isinstance(value, float) and not math.isfinite(value))
        ):
            continue
        identifiers.add(parameters)
        yield parameters, kind, label, value


def read_snapshot() -> dict[str, object]:
    """Read the hardware sensors. Return an empty snapshot if necessary."""
    try:
        result = subprocess.run(
            ["/usr/bin/sensors", "-j"],
            capture_output=True,
            timeout=5,
            check=False,
        )
        snapshot = json.loads(result.stdout)
        return snapshot if isinstance(snapshot, dict) else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def main():
    """Publish the latest discovery table and return values to NetXMS."""
    rows = list(sensor_rows(read_snapshot()))
    table = RUNTIME / "sensor-table.tmp"
    table.write_text(
        TABLE_HEADER
        + "".join(
            f"{parameters}|{kind}|{label}\n"
            for parameters, kind, label, _ in rows
        )
    )
    table.replace(RUNTIME / "sensor-table")
    for parameters, _, _, value in rows:
        print(f"LMSensors.Value({parameters})={value}")


if __name__ == "__main__":
    main()
