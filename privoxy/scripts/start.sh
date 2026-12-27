#!/bin/bash
set -e -o pipefail

# shellcheck source=/dev/null
. /etc/transmission/environment-variables.sh
# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh

[[ "$WEBPROXY_ENABLED" =~ ^[Tt][Rr][Uu][Ee]$ ]] || exit 0
if [[ ! "$WEBPROXY_PORT" =~ ^[0-9]{4,5}$ ]] ||
    (( 10#$WEBPROXY_PORT < 1024 || 10#$WEBPROXY_PORT > 65535 )); then
    fatal_error "Privoxy requires WEBPROXY_PORT between 1024 and 65535"
fi

# Rebuild from the original on every reconnect. Never expose an unauthenticated
# proxy on all interfaces when the container's address cannot be determined.
if [[ -n "$WEBPROXY_BIND_ADDRESS" ]]; then
    address=$(python3 -c 'import ipaddress, sys; print(ipaddress.IPv4Address(sys.argv[1]))' "$WEBPROXY_BIND_ADDRESS")
else
    address=$(ip -o -4 addr show dev eth0 up | awk '
        $3 == "inet" && !found { split($4, ip, "/"); print ip[1]; found = 1 }')
    [[ -n "$address" && "$address" != 0.0.0.0 ]] || fatal_error "Privoxy could not find an IPv4 address on eth0"
fi
echo "Privoxy listening on $address:$WEBPROXY_PORT"
config=/etc/privoxy/config-vpn
awk -v listen="$address:$WEBPROXY_PORT" '
    tolower($1) != "listen-address"
    END { print "listen-address", listen }
' /etc/privoxy/config > "$config"

/usr/sbin/privoxy --user privoxy "$config"
sleep 1
pidof privoxy >/dev/null || fatal_error "Privoxy failed to start"
