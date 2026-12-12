# NetXMS Apps for Home Assistant

Install either app or both. Each app has its own settings and starts independently.

- [NetXMS Agent](netxms_agent/DOCS.md) collects host metrics from Home Assistant OS for a NetXMS server.
- [LLDP](lldp/DOCS.md) advertises the host to the connected switch so you can identify its physical port.

## Install

1. Open **Settings > Apps > Install app** in Home Assistant.
2. Open the menu and select **Repositories**.
3. Add `https://github.com/namezys/nextxms-hass`.
4. Select **NetXMS Agent** or **LLDP** and install it.
5. Open the **Documentation** tab of the installed app before you start it.

## LLDP and network topology

The Link Layer Discovery Protocol (LLDP) helps you find the switch port that connects to your Home Assistant host.
For example, check the switch's LLDP neighbor table before you move a cable or change a port's VLAN.
The host can advertise its name and management address even if you do not use NetXMS.

NetXMS can use LLDP data to map connections between devices. The app alone does not guarantee a link on the map.
See [LLDP setup and NetXMS requirements](lldp/DOCS.md#netxms-topology).

## NetXMS Agent disk access and SMART monitoring

Home Assistant Supervisor lets administrators turn off **Protection mode** in the Home Assistant interface.
For full disk access and SMART monitoring, follow these steps.

1. Sign in to Home Assistant as an administrator.
2. Open the **Info** tab for **NetXMS Agent**.
   On `hass.home.namezys.com`, use [this installation's Info tab][agent-info].
3. Turn off **Protection mode** only for this installation of **NetXMS Agent**.

[agent-info]: https://hass.home.namezys.com/hassio/addon/e504e711_netxms_agent/info

## HAOS Sensors template

Use the [HAOS Sensors template](templates/haos-sensors.xml) to collect temperatures and fan speeds automatically.
NetXMS creates a data collection item (DCI) for each sensor that the selected profile reports.
You can use the same template on hosts with different chips and sensor labels.

### How this differs from standard NetXMS

The [standard LMSENSORS subagent][lmsensors] in NetXMS 7.0 reads individual values through `libsensors`.
Use the chip and label from the output of `sensors` to configure each DCI.
For example, `LMSensors.Value(coretemp-isa-0000,Core 0)` reads the temperature of the first CPU core.
The subagent provides no sensor list or table for automatic discovery.

The app implements `LMSensors.Value(chip,id)` through a NetXMS data provider.
A [jq profile](netxms_agent/profiles/README.md) selects the readings and assigns their identifiers and display names.
The app also exposes the `LMSensors.Sensors` table for the standard NetXMS [Instance Discovery][discovery] mechanism.
You can query individual values without the template.

### How discovery works

The [setup guide](netxms_agent/DOCS.md#enable-automatic-sensor-discovery) explains how to import the template
and its NXSL script together from one XML file.

1. NetXMS automatically binds the template to any agent node that returns a nonempty `LMSensors.Sensors` table.
   The binding stays in place if the table becomes unavailable.
2. The template runs `HAOSSensorInstances` once for each sensor type. The script selects rows by `KIND`
   and maps each `PARAMETERS` value to its display name in `LABEL`.
3. NetXMS creates a DCI from the matching prototype. It uses °C for temperatures and rpm for fan speeds.

For example, the Mac mini profile can return this row.

| PARAMETERS          | KIND          | LABEL             |
| ------------------- | ------------- | ----------------- |
| `apple-smc,ambient` | `Temperature` | Enclosure ambient |

NetXMS creates the DCI `Temperature [Enclosure ambient]` and polls `LMSensors.Value(apple-smc,ambient)`.
The agent refreshes its local cache every 10 seconds. The server controls how often it polls and stores the value.

[lmsensors]: https://docs.netxms.org/admin/7.0/monitoring/hardware-monitoring/#_lm_sensors_subagent_linux
[discovery]: https://docs.netxms.org/admin/7.0/data-collection/concepts/#_instance_discovery

## Development credit

An AI agent wrote this implementation. The maintainer reads and approves the changes before commit.
