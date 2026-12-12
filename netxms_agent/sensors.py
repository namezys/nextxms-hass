import json
import math
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import NotRequired, TypedDict

RUNTIME = Path("/run/netxms")
TABLE_HEADER = "PARAMETERS|KIND|LABEL\n"
INPUT = re.compile(r"(temp|fan)[0-9]+_input")
KINDS = {"temp": "Temperature", "fan": "FanSpeed"}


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


class Reading(TypedDict):
    """Store a temperature or fan speed from the sensor command."""

    chip: str
    feature: str
    input: str
    kind: str
    value: int | float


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
            and item.get("kind") in KINDS.values()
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


def read_inputs(snapshot: dict[str, object]) -> Iterator[Reading]:
    """Get usable input values and keep the case of feature names."""
    for chip, chip_data in snapshot.items():
        if not isinstance(chip_data, dict):
            continue
        for feature, feature_data in chip_data.items():
            if not isinstance(feature_data, dict):
                continue
            for input_name, value in feature_data.items():
                match = INPUT.fullmatch(input_name)
                if (
                    not match
                    or type(value) not in (int, float)
                    or (isinstance(value, float) and not math.isfinite(value))
                ):
                    continue
                kind = KINDS[match[1]]
                if kind == "FanSpeed" and value < 0:
                    continue
                yield {
                    "chip": chip,
                    "feature": feature.strip(),
                    "input": input_name,
                    "kind": kind,
                    "value": value,
                }


def sensor_rows(
    snapshot: dict[str, object], profile: Profile | None
) -> Iterator[tuple[str, str, str, int | float]]:
    """Use the same readings for metric values and discovery rows."""
    readings = list(read_inputs(snapshot))
    if profile is None:
        for item in readings:
            if is_text(item["chip"], ",()|=") and is_text(
                item["feature"], "|"
            ):
                yield (
                    f"{item['chip']},{item['input']}",
                    item["kind"],
                    f"{item['chip']} {item['feature']}",
                    item["value"],
                )
        return

    for item in profile["sensors"]:
        keys = {
            (source["chip"], source["feature"]) for source in item["sources"]
        }
        value = max(
            (
                reading["value"]
                for reading in readings
                if reading["kind"] == item["kind"]
                and (reading["chip"], reading["feature"]) in keys
                and (not item.get("positive_only") or reading["value"] > 0)
            ),
            default=None,
        )
        if value is not None:
            yield (
                f"{item['chip']},{item['id']}",
                item["kind"],
                item["label"],
                value,
            )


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
    profile = json.loads((RUNTIME / "sensor-profile.json").read_text())
    rows = list(sensor_rows(read_snapshot(), profile))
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
