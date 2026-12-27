#!/bin/bash
# Legacy hook. Use the same shutdown path as openvpn/tunnelDown.sh, even
# when RPC is disabled, password protected, or listening on a custom port.
exec /etc/transmission/stop.sh "$@"
