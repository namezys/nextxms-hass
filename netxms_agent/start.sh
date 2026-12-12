#!/bin/bash
set -euo pipefail

/usr/bin/python3 /usr/local/libexec/netxms/configure_agent.py
level=$(jq -r '.log_level // "info"' /data/options.json)
case "$level" in
    warning) exec > >(grep --line-buffered -Ev '^[^ ]+ [^ ]+ \*[DI]\* \[') ;;
    error|fatal) exec > >(grep --line-buffered -Ev '^[^ ]+ [^ ]+ \*[DIW]\* \[') ;;
esac
exec /usr/bin/nxagentd -c /run/netxms/nxagentd.conf -f
