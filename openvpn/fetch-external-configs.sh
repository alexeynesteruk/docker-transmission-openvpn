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
    # Fetch the selected ref into a clean checkout. A saved clone can be on
    # another branch, in detached HEAD state or configured for another repo.
    root=$temp/repo
    git init -q "$root"
    git -C "$root" fetch --depth 1 -- "https://github.com/$GITHUB_CONFIG_SOURCE_REPO.git" "$GITHUB_CONFIG_SOURCE_REVISION"
    git -C "$root" checkout -q --detach FETCH_HEAD
    ;;
  *)
    fatal_error "Unknown VPN config source type: $VPN_CONFIG_SOURCE_TYPE"
    ;;
esac

provider_configs=$root/openvpn/$VPN_PROVIDER
if [[ ! -d $provider_configs || -L $root || -L $root/openvpn || -L $provider_configs ]]; then
  fatal_error "Could not find a config directory for ${VPN_PROVIDER^^}"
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
