def sensors:
  to_entries[]
  | .key as $chip
  | .value | objects | to_entries[]
  | (.key | gsub("^\\s+|\\s+$"; "")) as $feature
  | .value | objects | to_entries[]
  | select(.key | test("^(temp|fan)[0-9]+_input$"))
  | (.value | numbers | select(isfinite)) as $value
  | (if (.key | startswith("temp")) then "Temperature" else "FanSpeed" end) as $kind
  | select($kind != "FanSpeed" or $value >= 0)
  | {parameters: ($chip + "," + .key), kind: $kind,
     label: ($chip + " " + $feature), value: $value};

[sensors]
