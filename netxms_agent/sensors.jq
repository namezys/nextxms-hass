def inputs:
  to_entries[]
  | .key as $chip
  | .value | objects | to_entries[]
  | (.key | gsub("^\\s+|\\s+$"; "")) as $feature
  | .value | objects | to_entries[]
  | select(.key | test("^(temp|fan)[0-9]+_input$"))
  | (.value | numbers | select(isfinite)) as $value
  | (if (.key | startswith("temp")) then "Temperature" else "FanSpeed" end) as $kind
  | select($kind != "FanSpeed" or $value >= 0)
  | {chip: $chip, feature: $feature, input: .key, kind: $kind, value: $value};

[$profile[0] as $config
 | if $config == null then
     inputs
     | {parameters: (.chip + "," + .input), kind,
        label: (.chip + " " + .feature), value}
   else
     [inputs] as $readings
     | $config.sensors[] as $sensor
     | ([$readings[] as $reading
         | select($reading.kind == $sensor.kind)
         | select(any($sensor.sources[];
             .chip == $reading.chip and .feature == $reading.feature))
         | $reading.value
         | select(($sensor.positive_only | not) or . > 0)]
        | max | numbers) as $value
     | {parameters: ($sensor.chip + "," + $sensor.id), kind: $sensor.kind,
        label: $sensor.label, value: $value}
   end]
