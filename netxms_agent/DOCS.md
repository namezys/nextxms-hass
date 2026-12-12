# NetXMS Agent for Home Assistant OS

## Set up the app

This app supports AMD64 hosts and uses NetXMS Agent 7.0.6. The NetXMS server or proxy polls the agent directly.

The app shares the network, PID, and hostname namespaces of Home Assistant OS. It uses full hardware access
and `SYS_RAWIO` for disk discovery and SMART. Only install it on a host where you authorize this access.

1. Open **NetXMS Agent**.
2. Open **Configuration**.
3. Enter at least one NetXMS server or proxy in **NetXMS servers**.
4. Save the settings.
5. On the **Info** tab, turn off **Protection mode** for this app.
6. Start the app.
7. Check the **Log** tab for startup errors.
8. Set the agent address, port, and shared secret in the corresponding NetXMS node properties.

Enable **Start on boot** after you verify the configuration. Restart the app after changes to its settings or files.

| Option | Default | Description |
| ------ | ------- | ----------- |
| `log_level` | `info` | Set the [log level](#log-level) for the app and the agent. |
| `servers` | Required | Enter the IP addresses or host names of the NetXMS servers or proxies that poll the agent. |
| `listen_address` | `*` | Listen on all host interfaces or enter a local address. |
| `listen_port` | `4700` | Set the TCP port for direct agent connections. |
| `shared_secret` | Unset | Set the secret that the agent requires from each allowed server. Use the same secret in NetXMS. |
| `base_config` | Unset | Supply your own NetXMS base configuration. |
| `sensor_profile` | `auto` | Select `auto`, `macmini7_1`, `custom`, or `off`. |
| `sensor_filter` | Unset | Paste a jq profile for `custom` mode. |

The agent requires protocol encryption and assigns allowed servers the NetXMS `Servers` access level. The agent
keeps its identity and local database in `/data/netxms`. See the [NetXMS agent settings][netxms-config].

## Log level

| Log level | Python level | NetXMS `DebugLevel` | Agent messages |
| --------- | ------------ | ------------------ | -------------- |
| `trace`   | DEBUG        | 9                  | All messages |
| `debug`   | DEBUG        | 5                  | Debug messages through level 5 and all regular messages |
| `info`    | INFO         | 0                  | Information, warnings, and errors |
| `notice`  | INFO         | 0                  | Information, warnings, and errors |
| `warning` | WARNING      | 0                  | Warnings and errors |
| `error`   | ERROR        | 0                  | Errors |
| `fatal`   | CRITICAL     | 0                  | Errors |

NetXMS has no separate fatal severity. The app filters standard NetXMS text records on stdout at `info` and less
verbose levels. It keeps unmarked lines and stderr output.

**Caution:** The debug and trace logs include the full text of custom jq filters.
The app masks `SharedSecret` in the configuration preview and omits the contents of `base.conf`.

Set **Log level** to `debug` or `trace`. Restart the app and open **Log**.
The app prints the generated `profile.jq` before it checks the syntax. If the check fails, the log includes the jq error.
The app prints `nxagentd.conf` before agent startup.
Set the level back to `info` after inspection.

## Replace the base agent configuration

The [default base configuration](base.conf) is empty.
To replace it, open **Configuration** and select **Edit in YAML**. Enter the complete NetXMS fragment.

```yaml
base_config: |
  [Core]
  DebugLevel=1
```

You can also put a complete `base.conf` in `app_configs/<app_id>`. Remove the `base_config` option to use that file.
If both sources are absent, the app uses the default. Set `base_config: ""` to load an empty fragment.
Restart the app to apply the selected fragment. NetXMS loads it as an include file.

## Configure sensors

- **Auto** (`auto`) discovers temperatures and fan speeds from `sensors -j`. Use the chip name and input key
  in `LMSensors.Value`. For example, use `LMSensors.Value(coretemp-isa-0000,temp1_input)`.
- **Mac mini** (`macmini7_1`) enables the [Macmini7,1 profile](profiles/README.md#macmini71).
- **Custom** (`custom`) runs your [jq profile](#write-a-jq-profile) on the full sensor snapshot.
- **Off** (`off`) disables sensor collection.

## Write a jq profile

Select `custom`. Paste a single-line filter in **Custom jq filter** or use **Edit in YAML** for a multiline filter.
To load a file, clear `sensor_filter` and copy a complete `sensors.jq` into `app_configs/<app_id>`.
Use Samba, SSH, or a file editor with access to that folder. Restart the app after changes.

The app gives text in `sensor_filter` priority over the file. If the selected profile is missing or has a syntax error,
the app logs the reason and runs the agent without sensors.

The filter receives the full JSON object from `sensors -j`. Return one array of objects. Each object needs a unique
`parameters` value in the form `chip,id`, a `kind` of `Temperature` or `FanSpeed`, a `label`, and a numeric `value`.
Return an empty array when the snapshot has no usable values. Use degrees Celsius for temperature and RPM for fan speed.

This example reports the mean of the available CPU core temperatures:

```yaml
sensor_profile: custom
sensor_filter: |
  [(."coretemp-isa-0000" // {}) | to_entries[]
   | select(.key | startswith("Core "))
   | .value | to_entries[]
   | select(.key | test("^temp[0-9]+_input$"))
   | .value | numbers] as $cores
  | if ($cores | length) == 0 then []
    else [{parameters: "cpu,mean", kind: "Temperature",
           label: "Mean core temperature", value: ($cores | add / length)}]
    end
```

With this filter, query `LMSensors.Value(cpu,mean)` in NetXMS. The same row appears in `LMSensors.Sensors`.
The app checks jq syntax at startup. If the filter fails during collection, that sample has no sensor values.

## Enable automatic sensor discovery

1. Enable a sensor profile and start the app.
2. Configure the HAOS node in NetXMS for agent polling.
3. Download [haos-sensors.xml][template] from this repository.
4. Open **Import Configuration** in NetXMS and import the XML file.
5. Check for **Hardware > HAOS Sensors** in Templates and `HAOSSensorInstances` in the script library.
6. Wait for automatic binding and instance discovery. Check the node in **Data Collection**.

The template binds to each NetXMS agent node that returns a nonempty `LMSensors.Sensors` table.
The template keeps its binding if the table becomes unavailable.
The discovery script groups rows by `KIND`. NetXMS creates a data collection item (DCI) for each discovered sensor.
Each DCI uses `PARAMETERS` in `LMSensors.Value({instance})` and `LABEL` in its description.
Temperature DCIs use °C. Fan speed DCIs use rpm. Both use the server defaults for polling and retention.

## Verify metrics

Run queries from an allowed NetXMS server or proxy. Replace `192.0.2.10` with the Home Assistant host address.
If you configured a shared secret, you can test with the agent connection in the NetXMS client.

```sh
nxget 192.0.2.10 System.Uptime
nxget 192.0.2.10 System.ProcessCount
nxget -l 192.0.2.10 PhysicalDisk.Devices
nxget -T 192.0.2.10 LMSensors.Sensors
nxget 192.0.2.10 'LMSensors.Value(coretemp-isa-0000,temp1_input)'
```

The last command shows an example from **Auto** mode. Use the `PARAMETERS` value from your discovery table
as the arguments to `LMSensors.Value`. Configure the data collection item as a float.

The agent caches raw `sensors -j` output every 10 seconds in the `sensors` data provider.
For each `LMSensors.Value(chip,id)` request, the agent runs the profile on that cache with its built-in jq engine.
Use `sensors(keys)` to list chip names in the cached JSON. NetXMS controls the data collection interval.

Each request for `LMSensors.Sensors` runs `sensors -j` again. The jq command uses the same profile for discovery.
A new sensor can appear in the table before the next cache update.

SMART availability depends on the drive and controller. Check supported disks with `PhysicalDisk.Devices`.

[netxms-config]: https://docs.netxms.org/admin/7.0/agents/configuration/
[template]: https://raw.githubusercontent.com/namezys/nextxms-hass/main/templates/haos-sensors.xml
