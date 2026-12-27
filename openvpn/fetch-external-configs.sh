#!/bin/bash

set -euo pipefail

# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh

VPN_CONFIG_SOURCE_TYPE="${VPN_CONFIG_SOURCE_TYPE:-github_zip}"
GITHUB_CONFIG_SOURCE_REPO="${GITHUB_CONFIG_SOURCE_REPO:-haugene/vpn-configs-contrib}"
GITHUB_CONFIG_SOURCE_REVISION="${GITHUB_CONFIG_SOURCE_REVISION:-main}"

# Only replace the one provider directory selected by the entry point.
if [[ ! $VPN_PROVIDER =~ ^[a-z0-9][a-z0-9_.-]*$ || $VPN_PROVIDER_HOME != "/etc/openvpn/$VPN_PROVIDER" ]]; then
  fatal_error "Invalid provider directory"
fi

temp=$(mktemp -d /etc/openvpn/.configs.XXXXXXXX)
trap 'rm -rf "$temp"' EXIT
fresh_clone=false
case "$VPN_CONFIG_SOURCE_TYPE" in
  github_zip)
    url="https://github.com/$GITHUB_CONFIG_SOURCE_REPO/archive/$GITHUB_CONFIG_SOURCE_REVISION.zip"
    echo "Downloading provider configs from $url"
    curl -fsSL --proto "=https" --connect-timeout 15 --max-time 180 -o "$temp/configs.zip" "$url"
    unzip -q "$temp/configs.zip" -d "$temp/unpacked"
    roots=("$temp"/unpacked/*)
    [[ ${#roots[@]} == 1 ]] || fatal_error "Unexpected config archive layout"
    root=${roots[0]}
    ;;
  github_clone)
    # Always use a fresh checkout. For offline restarts, keep only the
    # selected provider's last snapshot, keyed by repository and revision.
    root=$temp/repo
    key=$(printf '%s\0' "$GITHUB_CONFIG_SOURCE_REPO" "$GITHUB_CONFIG_SOURCE_REVISION" "$VPN_PROVIDER" | git hash-object --stdin)
    cache=/etc/openvpn/.provider-cache/$key.zip
    git init -q "$root"
    if git -C "$root" fetch --depth 1 -- "https://github.com/$GITHUB_CONFIG_SOURCE_REPO.git" "$GITHUB_CONFIG_SOURCE_REVISION"; then
      git -C "$root" checkout -q --detach FETCH_HEAD
      fresh_clone=true
    elif [[ -s $cache ]]; then
      log "WARNING: Fetch failed. Using cached profiles for $VPN_PROVIDER at $GITHUB_CONFIG_SOURCE_REVISION"
      unzip -q "$cache" -d "$root"
    else
      fatal_error "Could not fetch VPN configs and no matching local snapshot exists"
    fi
    ;;
  *)
    fatal_error "Unknown VPN config source type: $VPN_CONFIG_SOURCE_TYPE"
    ;;
esac

provider_configs=$root/openvpn/$VPN_PROVIDER
if [[ ! -d $provider_configs || -L $root || -L $root/openvpn || -L $provider_configs ]]; then
  fatal_error "Could not find a config directory for ${VPN_PROVIDER^^}"
fi

if [[ $fresh_clone == true ]]; then
  mkdir -p /etc/openvpn/.provider-cache
  git -C "$root" archive --format=zip -o "$temp/snapshot.zip" HEAD -- "openvpn/$VPN_PROVIDER"
  mv -f "$temp/snapshot.zip" "$cache"
fi

echo "Installing configs for ${VPN_PROVIDER^^}"
# Renaming fails safely for a mounted directory instead of deleting its files.
if [[ -e $VPN_PROVIDER_HOME ]]; then
  mv "$VPN_PROVIDER_HOME" "$temp/previous"
fi
if ! mv "$provider_configs" "$VPN_PROVIDER_HOME"; then
  if [[ -d $temp/previous ]]; then
    mv "$temp/previous" "$VPN_PROVIDER_HOME"
  fi
  fatal_error "Failed to install provider configs"
fi
