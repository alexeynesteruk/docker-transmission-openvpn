#!/bin/bash

# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh || exit 1
set -o pipefail

listening() {
    [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] && (( $1 <= 65535 )) &&
        [[ -n "$(ss -H -ltn "sport = :$1")" ]]
}

# Check the actual service names, not similarly named CLI tools or hooks.
[[ "$(pidof openvpn)" =~ ^[0-9]+$ ]] || fatal_error "Expected one running OpenVPN process"
daemon_pid=$(pidof transmission-daemon)
[[ "$daemon_pid" =~ ^[0-9]+$ ]] || fatal_error "Expected one running Transmission process"
proxy_uid=null
if [[ "$WEBPROXY_ENABLED" =~ ^[Tt][Rr][Uu][Ee]$ ]]; then
    proxy_pid=$(pidof privoxy)
    [[ "$proxy_pid" =~ ^[0-9]+$ ]] || fatal_error "Expected one running Privoxy process"
    proxy_uid=$(id -u privoxy) || fatal_error "Missing Privoxy user"
    [[ $proxy_uid != 0 && $(ps -o uid= -p "$proxy_pid") =~ ^[[:space:]]*$proxy_uid$ ]] ||
        fatal_error "Unexpected Privoxy user"
    listening "$WEBPROXY_PORT" || fatal_error "Privoxy is not listening"
fi

# Check the configured listener without requiring or logging RPC credentials.
read -r device address rpc_port < /run/transmission-vpn || fatal_error "Missing tunnel state"
if [[ "$rpc_port" != disabled ]]; then
    listening "$rpc_port" || fatal_error "Transmission RPC is not listening"
fi

# A successful ping via the container's normal default route is not proof of
# a working VPN. Require the original address and send probes over that link.
tunnel_has_address "$device" "$address" || fatal_error "VPN tunnel address is unavailable"

# Detect a removed or flushed firewall even if the tunnel still answers.
uid=$(id -u abc) || fatal_error "Missing Transmission user"
[[ $uid != 0 && $(ps -o uid= -p "$daemon_pid") =~ ^[[:space:]]*$uid$ ]] ||
    fatal_error "Unexpected Transmission user"
nft -j list table inet transmission_vpn | jq -e --argjson uid "$uid" --argjson proxy "$proxy_uid" --arg dev "$device" '
    def protected($id):
        any(.[]; .chain == "output" and .expr[0].match.op == "==" and .expr[0].match.left.meta.key == "skuid"
            and .expr[0].match.right == $id and .expr[1].jump.target == "vpn_only");
    [.nftables[].rule | select(.)] as $rules |
    [$rules[] | select(.chain == "vpn_only") | .expr] as $vpn |
    any(.nftables[].chain; .name == "output" and .hook == "output")
    and ($rules | protected($uid) and ($proxy == null or protected($proxy)))
    and ($vpn[0][0].match | .left.meta.key == "oif" and .op == "==" and .right == $dev)
    and ($vpn[0][1] | has("return"))
    and ($vpn[-1] | map(select(has("counter") | not)) == [{"drop":null}])
' >/dev/null || fatal_error "Transmission VPN firewall is missing"

host=${HEALTH_CHECK_HOST:-google.com}
if [[ ! "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    # Resolve under the same firewall restriction as the daemon. Pass ping a
    # numeric address so it never repeats the lookup as root.
    host=$(setpriv --reuid="$uid" --regid=abc --clear-groups --no-new-privs \
        getent ahostsv4 "$host" | awk 'NR == 1 { print $1 }') || host=
    [[ -n $host ]] || fatal_error "DNS resolution failed for Transmission. Use a resolver reachable through the VPN."
fi
# Normalize ping errors, including exit code 2 which Docker reserves.
ping -n -4 -I "$device" -c 2 -w 10 -- "$host" || fatal_error "VPN connectivity check failed"
echo "VPN and Transmission are healthy"
