# Intel defaults and Macmini7,1 overrides from the macOS LMSENSORS backend.
def components:
  ["TC0D", "CPU die", ["TC0D"]],
  ["TC0P", "CPU proximity", ["TC0P"]],
  ["gpu-intel", "Intel GPU", ["TCGC"]],
  ["gpu-radeon", "Radeon GPU", ["TGDD"]],
  ["ssd", "SSD max", ["TH0X", "TH1X"]],
  ["ssd-nand", "SSD NAND max", ["Th0N"]],
  ["memory-max", "Memory max", ["TM0S", "TM1S", "TM2S", "TM3S"]],
  ["memory-proximity", "Memory proximity", ["TM0P", "TM0p"]],
  ["logic-board", "Logic board proximity", ["Tm0p"]],
  ["chipset", "Chipset", ["TPCD", "TPCd"]],
  ["vrm-max", "VRM max", ["TV0R", "TV1R", "TMVR"]],
  ["power-supply", "Power supply", ["Tp0C", "Tp0D"]],
  ["power-proximity", "Power supply proximity", ["TPSP"]],
  ["cpu-heatsink", "CPU heatsink", ["TC0H", "TC1H"]],
  ["gpu-heatsink", "GPU heatsink", ["TG0H"]],
  ["ambient", "Enclosure ambient", ["TA0P", "TA1P", "TA2P"]],
  ["wifi", "Wi-Fi proximity", ["TW0P"]],
  ["thunderbolt-max", "Thunderbolt max", ["Te0T", "Te0t"]],
  ["display", "Display proximity", ["TL0P"]];

def inputs($pattern):
  (. // {}) | to_entries[] | select(.value | type == "object")
  | (.value | to_entries[] | select(.key | test($pattern)) | .value | numbers) as $value
  | {key: (.key | sub("^\\s+"; "") | sub("\\s+$"; "")), value: $value};

def sensors:
  ."applesmc-isa-0300" as $smc
  | ([$smc | inputs("^temp[0-9]+_input$")] | from_entries) as $temperatures
  | (components as [$id, $label, $keys]
     | [$keys[] | $temperatures[.] | numbers | select(. > 0)] | max | numbers
     | {parameters: ("apple-smc," + $id), kind: "Temperature", label: $label, value: .}),
    ($smc | inputs("^fan[0-9]+_input$") | select(.key == "Exhaust" and .value >= 0)
     | {parameters: "applesmc-isa-0300,Exhaust", kind: "FanSpeed", label: .key, value: .value}),
    (."coretemp-isa-0000" | inputs("^temp[0-9]+_input$")
     | select(.key == "Package id 0" or .key == "Core 0" or .key == "Core 1")
     | {parameters: ("coretemp-isa-0000," + .key), kind: "Temperature",
        label: ("CPU " + (.key | ascii_downcase | rtrimstr(" id 0"))), value: .value});

[sensors]
