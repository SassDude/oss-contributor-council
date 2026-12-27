#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    printf '%s\n' 'Run as root.' >&2
    exit 1
fi

# Preview the administrator's sync plan.
printf 'Sync %s to the appliance cache\n' "${1:-/srv/mirror}"
