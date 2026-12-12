#!/bin/bash
set -euo pipefail

level=$(/usr/bin/python3 /usr/local/libexec/lldp/configure_lldp.py)
case "$level" in
    trace|debug) flags=-dddd ;;
    info|notice) flags=-ddd ;;
    warning) flags=-dd ;;
    error)
        flags=-dd
        exec 2> >(grep --line-buffered -vE '^[^ ]+ \[WARN' >&2)
        ;;
    fatal)
        flags=-dd
        exec 2> >(grep --line-buffered -vE '^[^ ]+ \[(WARN| ERR)' >&2)
        ;;
    *)
        echo "Select a valid log level." >&2
        exit 1
        ;;
esac
exec /usr/sbin/lldpd "$flags" -O /run/lldpd.conf
