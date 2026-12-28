#!/bin/bash

##
# Get some initial setup out of the way.
##

set -e

# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh

# Linux reserves PROC_NET_INIT_INO for the initial network namespace.
# Never install container routes or firewall rules on the host.
netns=$(stat -Lc %i /proc/self/ns/net)
[[ "$netns" != 4026531840 ]] || fatal_error "Host networking is unsupported. Use an isolated Docker network."

if [[ -n "$REVISION" ]]; then
  echo "Starting container with revision: $REVISION"
fi

# If openvpn-pre-start.sh exists, run it
if [[ -x /scripts/openvpn-pre-start.sh ]]; then
  echo "Executing /scripts/openvpn-pre-start.sh"
  /scripts/openvpn-pre-start.sh "$@"
  echo "/scripts/openvpn-pre-start.sh returned $?"
fi

# Keep explicit DNS overrides active when OpenVPN pushes peer DNS.
unset OVERRIDE_DNS_ACTIVE
while IFS= read -r var; do
  [[ -n "${!var}" ]] || continue
  if [[ -z ${OVERRIDE_DNS_ACTIVE:-} ]]; then
    echo "Using OVERRIDE_DNS addresses in /etc/resolv.conf"
    : > /etc/resolv.conf
    export OVERRIDE_DNS_ACTIVE=true
  fi
  printf 'nameserver %s\n' "${!var}" >> /etc/resolv.conf
done < <(compgen -e | grep -E '^OVERRIDE_DNS(_?[0-9]+)?$' | sort)

# Test DNS resolution
if ! nslookup "${HEALTH_CHECK_HOST:-google.com}" 1>/dev/null 2>&1; then
    echo "WARNING: initial DNS resolution test failed"
fi

# If create_tun_device is set, create /dev/net/tun
if [[ "${CREATE_TUN_DEVICE,,}" == "true" && ! -c /dev/net/tun ]]; then
  echo "Creating TUN device /dev/net/tun"
  mkdir -p /dev/net
  mknod /dev/net/tun c 10 200
  chmod 0666 /dev/net/tun
fi

##
# Configure OpenVPN.
# This basically means to figure out the config file to use as well as username/password
##

# A standalone URL can be used without a provider. Keep signed URLs out of xtrace.
set +x
if [[ -z "${OPENVPN_PROVIDER:-}" || "$OPENVPN_PROVIDER" == "**None**" ]]; then
  [[ -n "${OPENVPN_CONFIG_URL:-}" ]] || fatal_error "Set OPENVPN_PROVIDER or OPENVPN_CONFIG_URL."
  OPENVPN_PROVIDER=custom
fi
export OPENVPN_PROVIDER
export VPN_PROVIDER="${OPENVPN_PROVIDER,,}"
[[ $VPN_PROVIDER =~ ^[a-z0-9][a-z0-9_.-]*$ ]] || fatal_error "Invalid OpenVPN provider name"
export VPN_PROVIDER_HOME="/etc/openvpn/${VPN_PROVIDER}"
mkdir -p "$VPN_PROVIDER_HOME"

echo "Using OpenVPN provider: ${VPN_PROVIDER^^}"
CHOSEN_OPENVPN_CONFIG=
if [[ -n ${OPENVPN_CONFIG_URL:-} ]]; then
  echo "Downloading OpenVPN config"
  CHOSEN_OPENVPN_CONFIG=$VPN_PROVIDER_HOME/downloaded_config.ovpn
  download=$(mktemp "$VPN_PROVIDER_HOME/.download.XXXXXXXX")
  trap 'rm -f "$download"' EXIT
  curl -fsSL --connect-timeout 15 --max-time 120 -o "$download" -- "$OPENVPN_CONFIG_URL"
  [[ -s $download ]] || fatal_error "Downloaded an empty OpenVPN config"
  mv -f "$download" "$CHOSEN_OPENVPN_CONFIG"
  trap - EXIT
fi
if [[ $DEBUG != false ]]; then set -x; fi

if [[ -z ${CHOSEN_OPENVPN_CONFIG} ]]; then

  # Support pulling configs from external config sources
  VPN_CONFIG_SOURCE="${VPN_CONFIG_SOURCE:-auto}"
  VPN_CONFIG_SOURCE="${VPN_CONFIG_SOURCE,,}" # to lowercase

  echo "Running with VPN_CONFIG_SOURCE ${VPN_CONFIG_SOURCE}"

  setup=$VPN_PROVIDER_HOME/configure-openvpn.sh
  case "$VPN_CONFIG_SOURCE" in
    auto)
      # An executable installed by a previous external fetch must not turn
      # that provider into an internal one on the next container start.
      case "$VPN_PROVIDER" in
        custom|cyberghost)
          echo "Looking for a mounted config in $VPN_PROVIDER_HOME"
          VPN_CONFIG_SOURCE=custom
          ;;
        ipvanish|nordvpn|pia) VPN_CONFIG_SOURCE=internal ;;
        *) VPN_CONFIG_SOURCE=external ;;
      esac
      ;;
    custom|internal|external) ;;
    *) fatal_error "Unknown VPN config source: $VPN_CONFIG_SOURCE" ;;
  esac

  # Zip archives can lose execute bits. Only make an exception for a setup
  # script just downloaded from the project's default config repository.
  trusted_zip=false
  if [[ "$VPN_CONFIG_SOURCE" == external && "$VPN_PROVIDER" != custom ]]; then
    /etc/openvpn/fetch-external-configs.sh
    if [[ ${VPN_CONFIG_SOURCE_TYPE:-github_zip} == github_zip &&
          ${GITHUB_CONFIG_SOURCE_REPO:-haugene/vpn-configs-contrib} == haugene/vpn-configs-contrib ]]; then
      trusted_zip=true
    fi
  fi

  if [[ $VPN_CONFIG_SOURCE != custom && -f $setup && ! -L $setup &&
        ( -x $setup || $trusted_zip == true ) ]]; then
    echo "Executing setup script for $OPENVPN_PROVIDER"
    # Preserve $PWD in case it changes when sourcing the script
    pushd -n "$PWD" > /dev/null
    # shellcheck source=/dev/null
    . "$setup"
    # Some providers enable nounset and pipefail for their own setup.
    set +u
    set +o pipefail
    # Restore previous PWD
    popd > /dev/null
  fi
fi

if [[ -z ${CHOSEN_OPENVPN_CONFIG:-""} ]]; then
  # We still don't have a config. The user might have set a config in OPENVPN_CONFIG.
  if [[ -n "${OPENVPN_CONFIG-}" ]]; then
    readarray -t OPENVPN_CONFIG_ARRAY <<< "${OPENVPN_CONFIG//,/$'\n'}"

    ## Trim leading and trailing spaces from all entries. Inefficient as all heck, but works like a champ.
    for i in "${!OPENVPN_CONFIG_ARRAY[@]}"; do
      OPENVPN_CONFIG_ARRAY[i]="${OPENVPN_CONFIG_ARRAY[i]#"${OPENVPN_CONFIG_ARRAY[i]%%[![:space:]]*}"}"
      OPENVPN_CONFIG_ARRAY[i]="${OPENVPN_CONFIG_ARRAY[i]%"${OPENVPN_CONFIG_ARRAY[i]##*[![:space:]]}"}"
    done

    for name in "${OPENVPN_CONFIG_ARRAY[@]}"; do
      if [[ -z $name || $name == /* || "/$name/" == *"/../"* ]]; then
        fatal_error "Invalid OPENVPN_CONFIG entry"
      fi
    done

    OPENVPN_CONFIG=${OPENVPN_CONFIG_ARRAY[0]}
    if (( ${#OPENVPN_CONFIG_ARRAY[@]} > 1 )); then
      if [[ ${OPENVPN_CONFIG_SEQUENTIAL:-false} == false ]]; then
        OPENVPN_CONFIG=${OPENVPN_CONFIG_ARRAY[RANDOM % ${#OPENVPN_CONFIG_ARRAY[@]}]}
        echo "Randomly selected $OPENVPN_CONFIG"
      else
        # Ignore stale rotation state after changing the configured endpoints.
        state=/data/openvpn/OPENVPN_CONFIG
        requested=$(IFS=,; printf '%s' "${OPENVPN_CONFIG_ARRAY[*]}")
        if [[ -f $state ]]; then
          saved=$(cat "$state")
          if [[ ${#saved} -eq ${#requested} && ",$requested,$requested," == *",$saved,"* ]]; then
            IFS=, read -r -a OPENVPN_CONFIG_ARRAY <<< "$saved"
          fi
        fi
        OPENVPN_CONFIG=${OPENVPN_CONFIG_ARRAY[0]}
        echo "Sequentially selected $OPENVPN_CONFIG"
        mkdir -p /data/openvpn/
        next=$(mktemp "$state.XXXXXXXX")
        (IFS=,; printf '%s,%s' "${OPENVPN_CONFIG_ARRAY[*]:1}" "$OPENVPN_CONFIG") > "$next"
        mv -f "$next" "$state"
      fi
    fi

    # VyprVPN dropped the key-size suffix on its external profiles. Prefer
    # an exact match if a provider still carries the old filename.
    if [[ $VPN_PROVIDER == vyprvpn && ! -f $VPN_PROVIDER_HOME/$OPENVPN_CONFIG.ovpn &&
          $OPENVPN_CONFIG =~ ^(.+)-(128|256)$ ]]; then
      legacy_name=${BASH_REMATCH[1]}
      if [[ -f $VPN_PROVIDER_HOME/$legacy_name.ovpn ]]; then
        OPENVPN_CONFIG=$legacy_name
      fi
    fi

    # Check that the chosen config exists.
    if [[ -f "${VPN_PROVIDER_HOME}/${OPENVPN_CONFIG}.ovpn" ]]; then
      echo "Starting OpenVPN using config ${OPENVPN_CONFIG}.ovpn"
      CHOSEN_OPENVPN_CONFIG="${VPN_PROVIDER_HOME}/${OPENVPN_CONFIG}.ovpn"
    else
      echo "Supplied config ${OPENVPN_CONFIG}.ovpn could not be found."
      echo "Your options for this provider are:"
      find "$VPN_PROVIDER_HOME" -name "*.ovpn" -printf "%f\n"
      echo "NB: Remember to not specify .ovpn as part of the config name."
      exit 1 # No longer fall back to default. The user chose a specific config - we should use it or fail.
    fi
  elif [[ $VPN_PROVIDER == vyprvpn && ! -f $VPN_PROVIDER_HOME/default.ovpn ]]; then
    # External VyprVPN bundles have no default. Preserve the provider's
    # previous random selection without splitting names containing spaces.
    profiles=()
    for profile in "$VPN_PROVIDER_HOME"/*.ovpn; do
      if [[ -f $profile && -s $profile ]]; then
        profiles+=("$profile")
      fi
    done
    (( ${#profiles[@]} )) || fatal_error "No VyprVPN profiles available"
    CHOSEN_OPENVPN_CONFIG=${profiles[RANDOM % ${#profiles[@]}]}
    echo "Randomly selected $CHOSEN_OPENVPN_CONFIG"
  else
    echo "No VPN configuration provided. Using default."
    CHOSEN_OPENVPN_CONFIG="${VPN_PROVIDER_HOME}/default.ovpn"
  fi
fi

if [[ ! -f $CHOSEN_OPENVPN_CONFIG || ! -s $CHOSEN_OPENVPN_CONFIG ]]; then
  fatal_error "OpenVPN config missing or empty: $CHOSEN_OPENVPN_CONFIG"
fi

export MODIFY_CHOSEN_CONFIG="${MODIFY_CHOSEN_CONFIG:-true}"
# The config file we're supposed to use is chosen, modify it to fit this container setup
if [[ "${MODIFY_CHOSEN_CONFIG,,}" == "true" ]]; then
  profile_dir=${CHOSEN_OPENVPN_CONFIG%/*}
  if [[ ! -w $CHOSEN_OPENVPN_CONFIG || ! -w $profile_dir ]]; then
    # Modify a private copy of a read-only bind mount, but resolve external
    # keys against the original provider directory.
    mkdir -p /run/openvpn
    cp "$CHOSEN_OPENVPN_CONFIG" /run/openvpn/active.ovpn
    CHOSEN_OPENVPN_CONFIG=/run/openvpn/active.ovpn
  fi
  /etc/openvpn/modify-openvpn-config.sh "$CHOSEN_OPENVPN_CONFIG" --directory "$profile_dir"
fi

# If openvpn-post-config.sh exists, run it
if [[ -x /scripts/openvpn-post-config.sh ]]; then
  echo "Executing /scripts/openvpn-post-config.sh"
  /scripts/openvpn-post-config.sh "$CHOSEN_OPENVPN_CONFIG"
  echo "/scripts/openvpn-post-config.sh returned $?"
fi

mkdir -p /config
# Install credentials privately, including when replacing a less restrictive
# file left by an older image. Leave directly mounted credentials untouched.
set +x
write_credentials() (
  temp=$(mktemp /config/.credentials.XXXXXXXX)
  trap 'rm -f "$temp"' EXIT
  cat > "$temp"
  mv -f "$temp" "$1"
)

if [[ -f /run/secrets/openvpn_creds ]]; then
  write_credentials /config/openvpn-credentials.txt < /run/secrets/openvpn_creds
elif [[ "${OPENVPN_USERNAME-**None**}" == "**None**" || "${OPENVPN_PASSWORD-**None**}" == "**None**" ]]; then
  [[ -s /config/openvpn-credentials.txt ]] || fatal_error "OpenVPN credentials not set."
  echo "Using existing OpenVPN credentials"
else
  printf '%s\n%s\n' "$OPENVPN_USERNAME" "$OPENVPN_PASSWORD" | write_credentials /config/openvpn-credentials.txt
fi

if [[ -f /run/secrets/rpc_creds ]]; then
  # Read the secret even when an earlier startup already wrote the same file.
  mapfile -t rpc_creds < /run/secrets/rpc_creds
  (( ${#rpc_creds[@]} >= 2 )) || fatal_error "Expected two lines in rpc_creds."
  export TRANSMISSION_RPC_USERNAME="${rpc_creds[0]%$'\r'}"
  export TRANSMISSION_RPC_PASSWORD="${rpc_creds[1]%$'\r'}"
  unset rpc_creds
fi
printf '%s\n%s\n' "${TRANSMISSION_RPC_USERNAME-}" "${TRANSMISSION_RPC_PASSWORD-}" |
  write_credentials /config/transmission-credentials.txt
if [[ $DEBUG != false ]]; then set -x; fi

# Persist transmission settings for use by transmission-daemon
export CONFIG="${CHOSEN_OPENVPN_CONFIG}"
python3 /etc/openvpn/persistEnvironment.py /etc/transmission/environment-variables.sh

# Discover the gateway without evaluating routing data as shell commands.
if [[ "${ENABLE_UFW,,}" == true || -n ${LOCAL_NETWORK:-} ]]; then
  read -r GW INT < <(ip -4 route show default | awk '$2 == "via" && $4 == "dev" && $5 !~ /^tun/ { print $3, $5; exit }') ||
    fatal_error "Unable to determine the network gateway"
  gateway_source=$GW
  if [[ "${ENABLE_UFW,,}" == true && "${UFW_ALLOW_GW_NET,,}" == true ]]; then
    gateway_source=$(ip -4 route show dev "$INT" scope link | awk 'NR == 1 {print $1}')
    [[ -n $gateway_source ]] || fatal_error "Unable to determine the gateway network"
  fi
fi

# UFW requires an explicit protocol when allowing a range of peer ports.
ufwAllowPort() {
  if [[ $1 == *:* ]]; then
    ufw allow "$1/tcp"
    ufw allow "$1/udp"
  else
    ufw allow "$1"
  fi
}

ufwAllowLocalAccess() {
  local source=$1 port
  ufw allow from "$source" to any port "$TRANSMISSION_RPC_PORT"
  for port in "${extra_ports[@]}"; do
    ufw allow from "$source" to any port "$port"
  done
}

if [[ "${ENABLE_UFW,,}" == "true" ]]; then
  if [[ "${UFW_DISABLE_IPTABLES_REJECT,,}" == "true" ]]; then
    # A horrible hack to ufw to prevent it detecting the ability to limit and REJECT traffic
    sed -i 's/return caps/return []/g' /usr/lib/python3/dist-packages/ufw/util.py
    # force a rewrite on the enable below
    echo "Disable and blank firewall"
    ufw disable
    echo "" > /etc/ufw/user.rules
  fi

  # Enable firewall
  echo "enabling firewall"
  sed -i -e s/IPV6=yes/IPV6=no/ /etc/default/ufw
  ufw enable

  if [[ "${TRANSMISSION_PEER_PORT_RANDOM_ON_START,,}" == true ]]; then
    ufwAllowPort "${TRANSMISSION_PEER_PORT_RANDOM_LOW:-49152}:${TRANSMISSION_PEER_PORT_RANDOM_HIGH:-65535}"
  else
    ufwAllowPort "${TRANSMISSION_PEER_PORT:-51413}"
  fi

  if [[ "${WEBPROXY_ENABLED,,}" == true ]]; then
    ufwAllowPort "$WEBPROXY_PORT"
  fi
  read -r -a extra_ports <<< "${UFW_EXTRA_PORTS//,/ }"
  ufwAllowLocalAccess "$gateway_source"
fi

if [[ -n "${LOCAL_NETWORK:-}" ]]; then
  read -r -a local_networks <<< "${LOCAL_NETWORK//,/ }"
  for localNet in "${local_networks[@]}"; do
    echo "adding route to local network $localNet via $GW dev $INT"
    ip route replace "$localNet" via "$GW" dev "$INT"
    if [[ "${ENABLE_UFW,,}" == true ]]; then
      ufwAllowLocalAccess "$localNet"
    fi
  done
fi

# If routes-post-start.sh exists, run it
if [[ -x /scripts/routes-post-start.sh ]]; then
  echo "Executing /scripts/routes-post-start.sh"
  /scripts/routes-post-start.sh "$@"
  echo "/scripts/routes-post-start.sh returned $?"
fi

if [[ -n $SELFHEAL && ${SELFHEAL,,} != false ]]; then
  # A failure in the background process would leave the container running
  # without the requested watchdog. Check its options synchronously.
  /etc/scripts/selfheal.sh --check-config
  /etc/scripts/selfheal.sh &
fi

# Split options without pathname expansion or shell evaluation. Keep the
# container's lifecycle hooks in effect even when a profile specifies hooks.
set +x
read -r -a opts <<< "${OPENVPN_OPTS//$'\n'/ }"
exec openvpn "${opts[@]}" --config "$CHOSEN_OPENVPN_CONFIG" \
  --up-delay --dns-updown disable --script-security 2 --route-up /etc/openvpn/tunnelUp.sh --route-pre-down /etc/openvpn/tunnelDown.sh
