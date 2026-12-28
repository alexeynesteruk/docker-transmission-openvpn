#!/bin/bash
# Sourced by start.sh. Keep the caller's working directory and shell options.

nordvpn_request() {
  curl --fail --silent --show-error --globoff --location --proto '=https' \
    --connect-timeout 15 --max-time 60 "$@"
}

nordvpn_recommend() (
  set -o pipefail
  api=https://api.nordvpn.com/v1/servers
  country=$1 category=$2 protocol=$3
  query="filters[servers_technologies][identifier]=openvpn_$protocol&limit=1"

  # Fetch metadata only for requested filters. Pass user inputs to jq as data.
  if [[ -n $country ]]; then
    id=$(nordvpn_request "$api/countries" | jq -er --arg country "${country//_/ }" '
        ($country | ascii_downcase) as $match |
        .[] | select((.name // "" | ascii_downcase) == $match or
                     (.code // "" | ascii_downcase) == $match) | .id') || {
      printf 'NordVPN could not resolve NORDVPN_COUNTRY=%s\n' "$country" >&2
      exit 1
    }
    [[ $id =~ ^[0-9]+$ ]] || exit 1
    query+="&filters[country_id]=$id"
  fi

  if [[ -n $category ]]; then
    group=$(nordvpn_request "$api/groups" | jq -er --arg category "$category" '
        ($category | ascii_downcase) as $match |
        .[] | select((.identifier | ascii_downcase) == $match or
                     (.identifier | ascii_downcase) == ("legacy_" + $match) or
                     (.title // "" | ascii_downcase) == $match) | .identifier') || {
      printf 'NordVPN could not resolve NORDVPN_CATEGORY=%s\n' "$category" >&2
      exit 1
    }
    [[ $group =~ ^[A-Za-z0-9_-]+$ ]] || exit 1
    query+="&filters[servers_groups][identifier]=$group"
  fi

  nordvpn_request "$api/recommendations?$query" | jq -er '.[0].hostname | strings'
)

nordvpn_check_profile() {
  # A later proto directive or a per-remote transport can override the first.
  awk -v transport="$2" '
    function matches(proto) {
      return transport == "udp" ? proto ~ /^udp[46]?$/ : proto ~ /^tcp[46]?(-client)?$/
    }
    { sub(/\r$/, ""); sub(/[[:space:]]+[#;].*$/, ""); sub(/^--/, "", $1) }
    $1 == "proto" {
      if (NF != 2 || !matches($2)) invalid = 1
      protocol = 1
    }
    $1 == "remote" {
      if ($2 !~ /^[a-zA-Z0-9.:_-]+$/ || NF > 4 ||
          (NF >= 3 && ($3 !~ /^[0-9]+$/ || $3 < 1 || $3 > 65535)) ||
          (NF == 4 && !matches($4))) invalid = 1
      remote = 1
    }
    $1 ~ /^(config|plugin|script-security|up|down|route-up|route-pre-down|ipchange|tls-verify|iproute)$/ { invalid = 1 }
    END { exit !(protocol && remote && !invalid) }
  ' "$1"
}

nordvpn_configure() {
  local home country category protocol server url temp
  home=${VPN_PROVIDER_HOME:-$(dirname -- "${BASH_SOURCE[0]}")}
  country=${NORDVPN_COUNTRY:-}
  category=${NORDVPN_CATEGORY:-}
  protocol=${NORDVPN_PROTOCOL:-udp}
  server=${NORDVPN_SERVER:-}

  # Keep the documented diagnostic presets.
  case ${NORDVPN_TESTS:-} in
    '') ;;
    1) server='' country='' category='' protocol=udp ;;
    2) server='' country=EE category='' protocol=tcp ;;
    3) server='' country=EE category=legacy_obfuscated_servers protocol=tcp ;;
    4) country=US category='' protocol=tcp ;;
    *) echo 'Expected NORDVPN_TESTS to be 1, 2, 3 or 4' >&2; return 1 ;;
  esac

  protocol=$(printf '%s' "$protocol" | tr '[:upper:]' '[:lower:]')
  protocol=${protocol#openvpn_}
  case $protocol in
    tcp|udp) ;;
    *) echo 'Expected NORDVPN_PROTOCOL to be tcp or udp' >&2; return 1 ;;
  esac

  if [[ -z $server ]]; then
    server=$(nordvpn_recommend "$country" "$category" "$protocol") || {
      printf 'NordVPN recommendation failed for country=%s category=%s protocol=%s\n' \
        "$country" "$category" "$protocol" >&2
      return 1
    }
  fi
  server=$(printf '%s' "$server" | tr '[:upper:]' '[:lower:]')
  if [[ ! $server =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.nordvpn\.com$ ]]; then
    echo 'Expected a NordVPN server name such as sg460.nordvpn.com' >&2
    return 1
  fi

  # Never replace an existing profile with an error page or partial download.
  url="https://downloads.nordcdn.com/configs/files/ovpn_$protocol/servers/$server.$protocol.ovpn"
  printf 'Downloading NordVPN configuration for %s (%s)\n' "$server" "$protocol" >&2
  temp=$(mktemp "$home/.nordvpn.XXXXXXXX") || return 1
  if ! nordvpn_request --output "$temp" "$url" ||
      ! nordvpn_check_profile "$temp" "$protocol" ||
      ! mv -f "$temp" "$home/$server.ovpn"; then
    rm -f "$temp"
    echo 'NordVPN failed to download a valid OpenVPN profile' >&2
    return 1
  fi
  export OPENVPN_CONFIG="$server"
}

nordvpn_configure
