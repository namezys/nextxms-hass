# LLDP for Home Assistant OS

The Link Layer Discovery Protocol (LLDP) lets devices share their identity over a direct network link.
The app runs [lldpd](https://lldpd.github.io/) on AMD64 and ARM64 hosts.
It works without NetXMS Agent or a NetXMS server.

## Set up the app

**Caution:** By default, the app advertises the host identity and management addresses on all physical interfaces.
Select specific interfaces before startup if you only want to advertise on trusted links.

1. Enable LLDP reception on the connected switch port.
2. Install **LLDP** from **NetXMS Apps** in Home Assistant.
3. Open **Configuration**.
4. Set **Network interfaces** to the host interface name if you want to limit advertisements.
5. Check the system name, description, and management address.
6. Save the settings.
7. Start the app.
8. Check the **Log** tab for errors.
9. Find the host name in the LLDP neighbor table on the switch.
10. Enable **Start on boot** if you want the app to start automatically.

Restart the app after you change its settings.

## Options

| Option | Default | Description |
| ------ | ------- | ----------- |
| `interfaces` | All physical interfaces | Enter a comma-separated list of interface names or patterns. For example, `en*,!enp2s0` excludes `enp2s0` from the `en*` group. |
| `system_name` | Host name | Override the name that the switch displays for the host. |
| `system_description` | `Home Assistant OS` | Enter a short description of the host. |
| `management_address` | Automatic | Enter one IPv4 or IPv6 address to advertise. This setting does not assign an address to the host. |
| `mode` | `tx-only` | Select `tx-only` to send, `rx-only` to receive, or `rx-and-tx` to do both. |
| `log_level` | `info` | Select `trace`, `debug`, `info`, `notice`, `warning`, `error`, or `fatal`. |

With automatic selection, `lldpd` uses the first available IPv4 and IPv6 addresses.
If the switch shows a container address, set `management_address` to the host address on your network.

For example, use **Edit in YAML** to advertise on one interface.
Replace the example interface name and address with your own values.

```yaml
interfaces: enp3s0
system_name: ha-office
system_description: Home Assistant OS
management_address: 192.0.2.10
mode: tx-only
log_level: info
```

The app uses the [standard lldpd settings](https://manpages.debian.org/trixie/lldpd/lldpcli.8.en.html)
for identifiers and timers. It sends advertisements every 30 seconds in transmit modes.
The default time to live is 120 seconds. A switch can retain an old entry until this time expires.

In `rx-only` mode, the host sends no advertisements. The app does not create Home Assistant entities for neighbors.

## Logs

Select `debug` or `trace` to see the generated configuration before startup.
Both levels enable the same daemon debug output. The `notice` and `info` levels also share one setting.
Use `warning`, `error`, or `fatal` to reduce the output.

## Network access

The app shares the host network and host name through `host_network` and `host_uts`.
It requests `NET_RAW` for Ethernet frames and `NET_ADMIN` for interface operations.
These permissions follow the
[lldpd container instructions](https://github.com/lldpd/lldpd/tree/1.0.18#installation-docker).
The app does not require full disk access.

## NetXMS topology

The switch can show the host on a specific port even if NetXMS does not show the link.
[NetXMS 7.0](https://docs.netxms.org/user/7.0/topology/) uses the Simple Network Management Protocol (SNMP)
to poll both devices and match their LLDP identifiers.
This app does not provide an SNMP agent. Installing NetXMS Agent alongside it does not enable SNMP.
