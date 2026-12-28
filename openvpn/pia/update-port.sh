#!/bin/bash
# Launched by transmission/start.sh with the effective home and OpenVPN route
# environment. Keep passwords, tokens and signed payloads out of xtrace and argv.
set +x
set -eo pipefail

gateway=${route_vpn_gateway:-${ifconfig_remote:-}}
host=${common_name:-}
if [[ ! $gateway =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ||
      ! $host =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ || -z $dev ]]; then
    echo 'PIA port forwarding requires the VPN gateway and authenticated peer name' >&2
    exit 1
fi

request=(curl --fail --silent --show-error --max-time 15 --retry 3 --retry-delay 5
         --interface "$dev" --noproxy '*')
# Connect to the private gateway while validating the server certificate
# against the same hostname OpenVPN authenticated.
gateway_request=("${request[@]}" --get --cacert /etc/openvpn/pia-ca.crt
                 --connect-to "$host:19999:$gateway:19999")

get_reservation() {
    local token response details
    token=$(jq -Rn '
      [inputs | rtrimstr("\r")] |
      if length >= 2 then {username: .[0], password: .[1]} else error("Missing PIA credentials") end
    ' < /config/openvpn-credentials.txt |
        "${request[@]}" --header 'Content-Type: application/json' --data-binary @- \
          https://www.privateinternetaccess.com/api/client/v2/token |
        jq -er '.token | strings | select(length > 0)') || {
        echo 'Failed to obtain a PIA authentication token' >&2
        exit 1
    }

    response=$(printf %s "$token" | "${gateway_request[@]}" --data-urlencode token@- \
        "https://$host:19999/getSignature" | jq -ec 'select(.status == "OK")') || {
        echo 'PIA did not issue a port forwarding signature for this server' >&2
        exit 1
    }
    payload=$(jq -er '.payload | strings | select(length > 0)' <<< "$response")
    signature=$(jq -er '.signature | strings | select(length > 0)' <<< "$response")
    details=$(printf %s "$payload" | base64 -d)
    port=$(jq -er '.port | numbers | select(. >= 1 and . <= 65535 and . == floor)' <<< "$details")
    expires=$(jq -er '.expires_at | strings | select(length > 0)' <<< "$details")
    expires=$(date -d "$expires" +%s)
    if (( expires <= $(date +%s) )); then
        echo 'PIA issued an expired port reservation' >&2
        exit 1
    fi
}

bind_port() {
    # curl's default retry list excludes TLS handshake EOFs. Replay the
    # idempotent bind with fresh pipes, keeping the same signed reservation.
    local response delay rc
    for delay in 0 5 10 20 40; do
        if (( delay )); then
            echo "Retrying PIA port binding in ${delay}s" >&2
            sleep "$delay"
        fi
        if response=$("${gateway_request[@]}" --retry 0 \
                --data-urlencode payload@/dev/fd/3 --data-urlencode signature@/dev/fd/4 \
                "https://$host:19999/bindPort" 3< <(printf %s "$payload") 4< <(printf %s "$signature")); then
            if jq -e '.status == "OK"' <<< "$response" >/dev/null; then
                return 0
            fi
            break
        else
            rc=$?
            case $rc in
                7|18|22|28|35|52|55|56|92) ;;
                *) break ;;
            esac
        fi
    done
    echo 'PIA failed to bind the requested port' >&2
    return 1
}

update_transmission() {
    local settings="$TRANSMISSION_HOME/settings.json" url rpc_port old_port username password attempt
    local -a remote
    url=$(jq -er '.["rpc-url"] // .rpc_url // "/transmission/"' "$settings")
    rpc_port=$(jq -er '.["rpc-port"] // .rpc_port // 9091' "$settings")
    [[ $url == /* && $rpc_port =~ ^[0-9]+$ ]] || exit 1
    remote=(transmission-remote "http://localhost:$rpc_port${url%/}")
    local TR_AUTH=
    if jq -e '.["rpc-authentication-required"] or .rpc_authentication_required' "$settings" >/dev/null; then
        {
            IFS= read -r username
            IFS= read -r password
        } < /config/transmission-credentials.txt
        TR_AUTH="$username:$password"
        remote+=(-ne)
    fi

    for ((attempt = 1; attempt <= 12; attempt++)); do
        if old_port=$(TR_AUTH=$TR_AUTH "${remote[@]}" -j -si |
                jq -er '.result.peer_port? // .arguments["peer-port"] |
                    numbers | select(. >= 1 and . <= 65535 and . == floor)'); then
            if [[ $ENABLE_UFW =~ ^[Tt][Rr][Uu][Ee]$ ]]; then
                if [[ $old_port != "$port" ]]; then
                    ufw deny "$old_port"
                fi
                # A recreated container can retain the peer port but lose its UFW rules.
                ufw allow "$port"
            fi
            if [[ $old_port != "$port" ]]; then
                TR_AUTH=$TR_AUTH "${remote[@]}" -p "$port"
            fi
            return 0
        fi
        sleep 5
    done
    echo 'Transmission RPC did not become ready for port forwarding' >&2
    exit 1
}

while true; do
    get_reservation
    bind_port
    update_transmission
    echo "PIA reserved port $port"
    # Renew the binding every 15 minutes. Refresh the reservation before expiry.
    while (( expires - $(date +%s) > 1800 )); do
        sleep 900
        bind_port
    done
    sleep 60
done
