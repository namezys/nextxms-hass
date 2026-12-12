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

Enable **Start on boot** after you verify the configuration. Restart the app after changes to its settings or sensor file.

| Option | Default | Description |
| ------ | ------- | ----------- |
| `servers` | Required | Enter the IP addresses or host names of the NetXMS servers or proxies that poll the agent. |
| `listen_address` | `*` | Listen on all host interfaces or enter a local address. |
| `listen_port` | `4700` | Set the TCP port for direct agent connections. |
| `shared_secret` | Unset | Set the secret that the agent requires from each allowed server. Use the same secret in NetXMS. |
| `sensor_profile` | `auto` | Select `auto`, `macmini7_1`, `custom`, `custom_jq`, or `off`. |
| `sensor_config` | Unset | Paste a complete JSON profile for `custom` mode. |
| `sensor_filter` | Unset | Paste a jq filter for `custom_jq` mode. |

The agent requires protocol encryption and assigns allowed servers the NetXMS `Servers` access level. The agent
keeps its identity and local database in `/data/netxms`. See the [NetXMS agent settings][netxms-config].

## Configure sensors

- **Auto** (`auto`) discovers temperatures and fan speeds from `sensors -j`. Use the chip name and input key
  in `LMSensors.Value`. For example, use `LMSensors.Value(coretemp-isa-0000,temp1_input)`.
- **Mac mini** (`macmini7_1`) enables the [Macmini7,1 profile](profiles/README.md#macmini71).
- **Custom** (`custom`) uses the complete profile from `sensor_config` or `sensors.json`.
- **Custom jq** (`custom_jq`) runs a [jq filter](#write-a-jq-filter) on the full sensor snapshot.
- **Off** (`off`) disables sensor collection.

In **Custom** mode, use one of these methods:

- Paste a complete, single-line JSON profile in **Custom sensor configuration**. Enable optional settings
  in the configuration form if the field is hidden.
- Select **Edit in YAML** from the configuration menu. Use a YAML literal block for a multiline JSON profile.

  ```yaml
  sensor_profile: custom
  sensor_config: |
    {
      "sensors": [
        {
          "chip": "coretemp-isa-0000",
          "id": "cpu-package",
          "kind": "Temperature",
          "label": "CPU package",
          "sources": [
            {"chip": "coretemp-isa-0000", "feature": "Package id 0"}
          ]
        }
      ]
    }
  ```

- Clear `sensor_config` to use a file. Copy a complete profile as `sensors.json` into `app_configs/<app_id>`.
  Use Samba, SSH, or a file editor with access to that folder. Inside the app, the file is `/config/sensors.json`.

Text in `sensor_config` has priority over the file. The app checks only the selected source. If that source is
missing, invalid, or specifies a different host model, the app logs the reason and runs the agent without sensors.

Each sensor contains a metric `chip` and `id`, a display `label`, a `kind`, and one or more `sources`. Match the
source `chip` and `feature` to the names in `sensors -j`. Names are case-sensitive. Use `Temperature` for degrees
Celsius or `FanSpeed` for RPM. The app uses the highest available reading for each sensor. Set `positive_only`
to `true` for a sensor to use only positive readings. Set the optional top-level `model` to require an exact DMI match.

## Write a jq filter

Select `custom_jq`. Paste a single-line filter in **Custom jq filter** or use **Edit in YAML** for a multiline filter.
To load a file, clear `sensor_filter` and copy `sensors.jq` into `app_configs/<app_id>`. Restart the app after changes.

The filter receives the full JSON object from `sensors -j`. Return one array of objects. Each object needs a unique
`parameters` value in the form `chip,id`, a `kind` of `Temperature` or `FanSpeed`, a `label`, and a numeric `value`.
Return an empty array when the snapshot has no usable values. Use degrees Celsius for temperature and RPM for fan speed.

This example reports the mean of the available CPU core temperatures:

```yaml
sensor_profile: custom_jq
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

With this filter, query `LMSensors.Value(cpu,mean)` in NetXMS. The same row appears in `HomeLab.Hardware.Sensors`.
The app checks jq syntax at startup. If the filter fails during collection, that sample has no sensor values.

## Verify metrics

Run queries from an allowed NetXMS server or proxy. Replace `192.0.2.10` with the Home Assistant host address.
If you configured a shared secret, you can test with the agent connection in the NetXMS client.

```sh
nxget 192.0.2.10 System.Uptime
nxget 192.0.2.10 System.ProcessCount
nxget -l 192.0.2.10 HomeLab.FileSystem.WritableMounts
nxget -l 192.0.2.10 PhysicalDisk.Devices
nxget -T 192.0.2.10 HomeLab.Hardware.Sensors
nxget 192.0.2.10 'LMSensors.Value(coretemp-isa-0000,temp1_input)'
```

The last command shows an example from **Auto** mode. Use the `PARAMETERS` value from your discovery table
as the arguments to `LMSensors.Value`. Configure the data collection item as a float.

If your NetXMS server has the HomeLab `lm-sensors` template, bind it to the node manually. Its automatic binding
checks for the native LMSENSORS subagent. This app supplies the table and values through an external provider.
The provider refreshes readings about every 10 seconds. NetXMS controls the data collection interval.

The agent lists `/data` as a writable mount when it matches the device of the HAOS `/mnt/data` mount. SMART
availability depends on the drive and controller. Check supported disks with `PhysicalDisk.Devices`.

[netxms-config]: https://docs.netxms.org/admin/7.0/agents/configuration/
