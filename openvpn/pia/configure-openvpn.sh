#!/bin/bash
# Sourced by start.sh. Keep provider-specific variables in the subshell.
(
    : "${VPN_PROVIDER_HOME:?Set VPN_PROVIDER_HOME}"
    installer=$(dirname -- "${BASH_SOURCE[0]}")/../installBundle.py
    if [[ -n ${PIA_CUSTOM_BUNDLE:-} ]]; then
        python3 "$installer" "$VPN_PROVIDER_HOME" --file "$PIA_CUSTOM_BUNDLE"
    else
        # PIA supports openvpn, openvpn-strong, openvpn-tcp and openvpn-strong-tcp.
        bundle=${PIA_OPENVPN_CONFIG_BUNDLE:-openvpn}
        if [[ ! $bundle =~ ^[a-zA-Z0-9_-]+$ ]]; then
            echo "Invalid PIA_OPENVPN_CONFIG_BUNDLE name" >&2
            exit 1
        fi
        python3 "$installer" "$VPN_PROVIDER_HOME" \
            --url "https://www.privateinternetaccess.com/openvpn/$bundle.zip"
    fi
)
