#!/bin/bash

# Sourced by start.sh. OpenVPN runs as root and needs the ordinary network
# to reach its server. Confine Transmission and the optional web proxy.
install_transmission_firewall() {
    local device=$1 uid=$2 port=$3 index proxy_uid proxy_jump='' reply_rules=''
    [[ $uid =~ ^[1-9][0-9]*$ ]] || fatal_error "Invalid Transmission firewall UID"

    # Match the kernel interface index, not a reusable name or source address.
    # Never accept a regular Ethernet device as the VPN.
    index=$(ip -j -d link show dev "$device" up | jq -er '
        .[] | select(.linkinfo.info_kind | IN("tun", "ovpn", "ovpn-dco", "ovpn-dco-v2")) | .ifindex
    ') || fatal_error "Cannot identify the active OpenVPN interface"
    [[ $index =~ ^[1-9][0-9]*$ ]] || fatal_error "Invalid OpenVPN interface index"

    local -a ports=()
    if [[ $port != disabled ]]; then
        ports+=("$port")
    fi
    if [[ ${WEBPROXY_ENABLED,,} == true ]]; then
        proxy_uid=$(id -u privoxy) || fatal_error "Missing Privoxy user"
        [[ $proxy_uid =~ ^[1-9][0-9]*$ ]] || fatal_error "Invalid Privoxy UID"
        proxy_jump="meta skuid $proxy_uid jump vpn_only"
        ports+=("$WEBPROXY_PORT")
    fi

    # Permit only replies to incoming local UI and proxy connections. Never
    # exempt established outbound peers, LAN destinations or loopback DNS.
    for port in "${ports[@]}"; do
        [[ $port =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || fatal_error "Invalid RPC or proxy port"
        reply_rules+="
            ct direction reply ct state established tcp sport $port ip daddr { 127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } return
            ct direction reply ct state established tcp sport $port ip6 daddr { ::1, fc00::/7, fe80::/10 } return"
    done

    # One atomic transaction for IPv4 and IPv6, independent of UFW. Leave
    # the policy installed during teardown and replace it on reconnect.
    nft -f - <<EOF || fatal_error "Cannot install VPN firewall. Check NET_ADMIN and kernel nftables support."
add table inet transmission_vpn
flush table inet transmission_vpn
table inet transmission_vpn {
    chain vpn_only {
        meta oif $index return
        $reply_rules
        counter drop
    }
    chain output {
        type filter hook output priority filter + 10; policy accept;
        meta skuid $uid jump vpn_only
        $proxy_jump
    }
}
EOF
    echo "VPN firewall active for Transmission UID $uid on $device (index $index)"
}
