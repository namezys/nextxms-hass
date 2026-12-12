#!/bin/bash
set -euo pipefail

runtime=/run/netxms

# A host with no sensor chips can return a nonzero status and an empty object.
snapshot=$(timeout 5 sensors -j 2>/dev/null) || snapshot='{}'
rows=$(
    printf '%s\n' "$snapshot" |
        timeout 5 jq -c -L "$runtime" -f "$runtime/sensor-filter.jq" |
        jq -rs '
          def metric_id:
            strings | test("^[^,()|=[:cntrl:]]+,[^,()|=[:cntrl:]]+\\z");
          if length != 1 or (.[0] | type) != "array" then
            error("The sensor filter must return one array.")
          else .[0] end
          | map(objects
          | select(.parameters | metric_id)
          | select(.kind == "Temperature" or .kind == "FanSpeed")
          | select(.label | strings | test("^[^|[:cntrl:]]+\\z"))
          | select(.value | numbers | isfinite))
          | unique_by(.parameters)[]
          | [.parameters, .kind, .label, .value] | join("|")
        '
) || rows=''

printf 'PARAMETERS|KIND|LABEL\n' > "$runtime/sensor-table.tmp"
while IFS='|' read -r parameters kind label value; do
    if [[ -z $parameters ]]; then
        continue
    fi
    printf '%s|%s|%s\n' "$parameters" "$kind" "$label" >> "$runtime/sensor-table.tmp"
    printf 'LMSensors.Value(%s)=%s\n' "$parameters" "$value"
done <<< "$rows"
mv "$runtime/sensor-table.tmp" "$runtime/sensor-table"
