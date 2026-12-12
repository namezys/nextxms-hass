#!/bin/bash
set -euo pipefail

/usr/bin/python3 /usr/local/libexec/netxms/configure_agent.py
exec /usr/bin/nxagentd -c /run/netxms/nxagentd.conf -f
