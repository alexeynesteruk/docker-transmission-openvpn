#!/bin/bash
python3 "$(dirname -- "${BASH_SOURCE[0]}")/../installBundle.py" "${VPN_PROVIDER_HOME:?Set VPN_PROVIDER_HOME}" \
    --url "https://configs.ipvanish.com/openvpn/v2.6.0-0/configs.zip"
