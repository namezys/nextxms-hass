# Sensor profile catalog

Select a built-in profile in **Configuration**. To modify one, copy the complete jq file into a
[custom profile](../DOCS.md#write-a-jq-profile).

| Profile | Setting | Hardware |
| ------- | ------- | -------- |
| [Auto](auto.jq) | `auto` (default) | Any host where `sensors -j` reports temperatures or fan speeds |
| [Macmini7,1](macmini7_1.jq) | `macmini7_1` | Intel Mac mini with DMI model `Macmini7,1` |

## Macmini7,1

This profile uses the Intel defaults and the Macmini7,1 mappings from the original macOS NetXMS agent.
On Home Assistant OS, Linux exposes the inputs through `applesmc` and `coretemp`.

- Match four-character SMC keys by exact case. Memory proximity uses `TM0P` and `TM0p`. Logic board proximity uses `Tm0p`.
- Report the highest positive reading from the keys for each SMC component. Skip the component if no key has a positive
  reading. For example, the enclosure ambient temperature uses `TA0P`, `TA1P`, and `TA2P`.
- Report the CPU package and each of the two cores separately from `coretemp`. Report temperatures in degrees Celsius.
- Report the `Exhaust` fan speed in RPM. A stopped fan can report `0`.
- Keep the existing NetXMS metric identifiers. Unmapped channels have no discovery row in this profile.

The profile covers the same channels as the original Home Assistant OS app. Actual readings depend on the hardware.
