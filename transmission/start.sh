#!/bin/bash

set -e -o pipefail

# Load credentials before enabling debug tracing.
# shellcheck source=/dev/null
. /etc/transmission/environment-variables.sh
# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh

# This script will be called with OpenVPN environment variables
# See https://openvpn.net/community-resources/reference-manual-for-openvpn-2-4/#scripting-and-environmental-variables
if ! tunnel_has_address "${dev:-}" "${ifconfig_local:-}"; then
  fatal_error "OpenVPN did not provide an active tunnel address"
fi
echo "Up script executed with device=$dev ifconfig_local=$ifconfig_local"

# Re-create `--up` command arguments to maintain compatibility with old user scripts
USER_SCRIPT_ARGS=("$dev" "${tun_mtu:-}" "${link_mtu:-}" "$ifconfig_local" "${ifconfig_remote:-}" "${script_context:-}")

# If transmission-pre-start.sh exists, run it
if [[ -x /scripts/transmission-pre-start.sh ]]; then
  echo "Executing /scripts/transmission-pre-start.sh"
  /scripts/transmission-pre-start.sh "${USER_SCRIPT_ARGS[@]}"
fi

echo "Updating TRANSMISSION_BIND_ADDRESS_IPV4 to the ip of $dev : $ifconfig_local"
# Preserve the selected address for scripts that reload the environment. Never
# edit arbitrary lines in the file, as they may be part of quoted credentials.
if [[ "$TRANSMISSION_BIND_ADDRESS_IPV4" != "$ifconfig_local" ]]; then
  printf 'export TRANSMISSION_BIND_ADDRESS_IPV4=%q\n' "$ifconfig_local" >> /etc/transmission/environment-variables.sh
fi
export TRANSMISSION_BIND_ADDRESS_IPV4=$ifconfig_local
# Do not listen on the container's public IPv6 interface on an IPv4-only VPN.
export TRANSMISSION_BIND_ADDRESS_IPV6=${ifconfig_ipv6_local:-::1}

if [[ "$TRANSMISSION_HOME" == /config/transmission-home &&
      ! -e "$TRANSMISSION_HOME/settings.json" && -f /data/transmission-home/settings.json ]]; then
  export TRANSMISSION_HOME=/data/transmission-home
  printf 'export TRANSMISSION_HOME=%q\n' "$TRANSMISSION_HOME" >> /etc/transmission/environment-variables.sh
  echo "Using legacy /data/transmission-home. Please migrate to /config/transmission-home."
fi

if [[ "combustion" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Combustion UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/combustion-release
fi

if [[ "kettu" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Kettu UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/kettu
fi

if [[ "transmission-web-control" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Transmission Web Control UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/transmission-web-control
fi

if [[ "flood-for-transmission" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Flood for Transmission UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/flood-for-transmission
fi

if [[ "shift" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Shift UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/shift
fi

if [[ "transmissionic" = "$TRANSMISSION_WEB_UI" ]]; then
  echo "Using Transmissionic UI, overriding TRANSMISSION_WEB_HOME"
  export TRANSMISSION_WEB_HOME=/opt/transmission-ui/transmissionic
fi

echo "Updating Transmission settings.json with values from env variables"
# Only the new home itself should be private. Keep parent directories traversable.
# shellcheck disable=SC2174
mkdir -p -m 700 -- "$TRANSMISSION_HOME"
python3 /etc/transmission/updateSettings.py /etc/transmission/default-settings.json "$TRANSMISSION_HOME/settings.json"

# Apply the effective umask and give the daemon ownership of the new settings.
# shellcheck source=transmission/userSetup.sh
. /etc/transmission/userSetup.sh

if [[ "$DROP_DEFAULT_ROUTE" =~ ^[Tt][Rr][Uu][Ee]$ ]]; then
    echo "DROPPING DEFAULT ROUTE"
    # Remove the original default route to avoid leaks.
    /sbin/ip route del default via "${route_net_gateway:?Missing original gateway}" || exit 1
fi

if [[ "true" = "$LOG_TO_STDOUT" ]]; then
  LOGFILE=/dev/stdout
else
  LOGFILE=${TRANSMISSION_HOME}/transmission.log
fi

rpc_port=$(jq -er '
  if .["rpc-enabled"] == false or .rpc_enabled == false then "disabled"
  else .["rpc-port"] // .rpc_port // 9091 end
' "$TRANSMISSION_HOME/settings.json")
# Install the kernel policy before the daemon can open its first socket.
# shellcheck source=transmission/firewall.sh
source /etc/transmission/firewall.sh
install_transmission_firewall "$dev" "$PUID" "$rpc_port"

echo "STARTING TRANSMISSION"
daemon_args=(-g "$TRANSMISSION_HOME" --logfile "$LOGFILE")
case ${TRANSMISSION_LOG_LEVEL,,} in
  trace|debug|info|warn|error|critical) daemon_args+=("--log-level=${TRANSMISSION_LOG_LEVEL,,}") ;;
  '') ;;
  *) log 'WARNING: Ignoring invalid TRANSMISSION_LOG_LEVEL' ;;
esac

# setpriv preserves the soft limit. Change only the daemon's limit, leaving
# later provider hooks and the hard ceiling supplied by Docker untouched.
hard_limit=$(ulimit -Hn)
soft_limit=${OPEN_FILES_LIMIT:-$hard_limit}
if [[ -n $OPEN_FILES_LIMIT && ! $OPEN_FILES_LIMIT =~ ^[1-9][0-9]*$ ]]; then
  log 'WARNING: Ignoring invalid OPEN_FILES_LIMIT'
  soft_limit=$hard_limit
fi
(
  if ! ulimit -Sn "$soft_limit"; then
    log "WARNING: Using the runtime hard limit of $hard_limit for open files"
    ulimit -Sn "$hard_limit"
  fi
  exec setpriv --reuid="$PUID" --regid="$PGID" --groups=users --no-new-privs --bounding-set=-all \
    /usr/bin/transmission-daemon "${daemon_args[@]}"
)
printf '%s %s %s\n' "$dev" "$ifconfig_local" "$rpc_port" > /run/transmission-vpn

# Configure port forwarding if applicable
provider=$(printf '%s' "$OPENVPN_PROVIDER" | tr '[:upper:]' '[:lower:]')
updater="/etc/openvpn/$provider/update-port.sh"
if [[ -x "$updater" && "${DISABLE_PORT_UPDATER:-false}" == false && "$rpc_port" != disabled ]]; then
  echo "Provider $OPENVPN_PROVIDER has a script for automatic port forwarding. Will run it now."
  echo "If you want to disable this, set environment variable DISABLE_PORT_UPDATER=true"
  # Stop this updater and its children together on tunnel teardown.
  setsid "$updater" &
  echo "$!" > /run/transmission-port-updater.pid
fi

# If transmission-post-start.sh exists, run it
if [[ -x /scripts/transmission-post-start.sh ]]; then
  echo "Executing /scripts/transmission-post-start.sh"
  /scripts/transmission-post-start.sh "${USER_SCRIPT_ARGS[@]}" || echo "WARNING: transmission-post-start.sh returned $?"
fi

echo "Transmission startup script complete."
