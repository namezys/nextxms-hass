#!/bin/bash
set -euo pipefail
umask 077

app=/usr/local/libexec/netxms
runtime=/run/netxms
options=/data/options.json
custom_filter=/config/sensors.jq
model_file=/sys/class/dmi/id/product_name

configure_sensors() {
    local mode filter
    mode=$(jq -er '.sensor_profile // "auto"' "$options") || return
    case "$mode" in
        auto)
            cp "$app/sensors.jq" "$runtime/sensor-filter.jq" || return
            ;;
        macmini7_1)
            if [[ ! -r "$model_file" || $(<"$model_file") != Macmini7,1 ]]; then
                printf 'The sensor profile requires model Macmini7,1.\n' >&2
                return 1
            fi
            cp "$app/profiles/macmini7_1.jq" "$runtime/sensor-filter.jq" || return
            ;;
        custom)
            filter=$(jq -er '.sensor_filter // "" | strings' "$options") || return
            if [[ $filter =~ [^[:space:]] ]]; then
                printf '%s\n' "$filter" > "$runtime/sensor-filter.jq" || return
            else
                cp "$custom_filter" "$runtime/sensor-filter.jq" || return
            fi
            ;;
        off)
            return 0
            ;;
        *)
            printf 'Select a valid sensor profile.\n' >&2
            return 1
            ;;
    esac
    if ! grep -q '[^[:space:]]' "$runtime/sensor-filter.jq"; then
        printf 'The sensor filter is empty.\n' >&2
        return 1
    fi
    jq -L "$runtime" -f "$runtime/sensor-filter.jq" </dev/null >/dev/null || return
    printf 'PARAMETERS|KIND|LABEL\n' > "$runtime/sensor-table" || return
    cat <<'CONF'
ExternalMetricProvider=/bin/bash /usr/local/libexec/netxms/collect-sensors.sh:10

[ExternalTable/HomeLab.Hardware.Sensors]
Command=/usr/bin/cat /run/netxms/sensor-table
InstanceColumns=PARAMETERS
Separator=\u124
DefaultColumnDataType=string
CONF
}

mkdir -p "$runtime" /data/netxms

jq -er '
  .servers as $servers
  | (.listen_address // "*") as $address
  | (.listen_port // 4700) as $port
  | (.shared_secret // "") as $secret
  | if ($servers | type) != "array" or ($servers | length) == 0
       or any($servers[]; type != "string" or (test("^[a-zA-Z0-9_.:/%\\-]+\\z") | not))
    then error("Enter at least one valid NetXMS server address.")
    elif ($address | type) != "string" or ($address | test("^[a-zA-Z0-9_.:,%*\\-]+\\z") | not)
    then error("Enter a valid listen address.")
    elif ($port | type) != "number" or $port < 1 or $port > 65535 or ($port | floor) != $port
    then error("Enter a listen port from 1 to 65535.")
    elif ($secret | type) != "string" or ($secret | length) > 88
         or ($secret | explode | any(. == 0 or . == 10 or . == 13))
    then error("Enter a shared secret of up to 88 characters on one line.")
    else
      "[Core]",
      "Servers=" + ($servers | join(",")),
      "ListenAddress=" + $address,
      "ListenPort=" + ($port | tostring),
      "DataDirectory=/data/netxms",
      "LogFile={stdout}",
      "ConfigIncludeDir=/etc/netxms-haos",
      "RequireEncryption=yes",
      "EnableActions=no",
      (if $secret == "" then "RequireAuthentication=no"
       else "RequireAuthentication=yes",
         "SharedSecret=\u0027" + ($secret | gsub("\u0027"; "\u0027\u0027")) + "\u0027"
       end)
    end
' "$options" > "$runtime/nxagentd.conf"

if ! configure_sensors >> "$runtime/nxagentd.conf"; then
    printf 'Sensor collection is off.\n' >&2
fi
exec /usr/bin/nxagentd -c "$runtime/nxagentd.conf" -f
