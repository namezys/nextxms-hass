# NetXMS Apps for Home Assistant

[NetXMS Agent](netxms_agent/DOCS.md) collects host metrics from Home Assistant OS for a NetXMS server.

## Install

1. Open **Settings > Apps > Install app** in Home Assistant.
2. Open the menu and select **Repositories**.
3. Add `https://github.com/namezys/nextxms-hass`.
4. Select **NetXMS Agent** and install it.
5. Follow the [configuration guide](netxms_agent/DOCS.md) before you start the app.

Import the [HAOS Sensors template](templates/haos-sensors.xml) into NetXMS for automatic sensor discovery.
See the [template setup guide](netxms_agent/DOCS.md#enable-automatic-sensor-discovery).

See the [sensor profile catalog](netxms_agent/profiles/README.md) for available profiles.

## Development credit

An AI agent wrote this implementation. The maintainer reads and approves the changes before commit.
