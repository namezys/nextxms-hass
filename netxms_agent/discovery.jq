def sensors:
  try (
    [readings]
    | select(length == 1) | .[0] | arrays
    | map(objects
        | select(.parameters | strings | test("^[^,()|=[:cntrl:]]+,[^,()|=[:cntrl:]]+\\z"))
        | select(.kind == "Temperature" or .kind == "FanSpeed")
        | select(.label | strings | test("^[^|[:cntrl:]]+\\z"))
        | select(.value | numbers | isfinite))
    | unique_by(.parameters)[]
  ) catch empty;

def discovery_table:
  "PARAMETERS|KIND|LABEL",
  (sensors | [.parameters, .kind, .label] | join("|"));
