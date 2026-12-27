# Install and upgrade

Run these commands from the root of this fork. Use a Linux Docker engine with the Compose plugin, a private bridge network, `NET_ADMIN`, `/dev/net/tun`, nftables and connection tracking. Docker Desktop needs a Linux VM with these features. Host networking is unsupported.

## Prepare the volumes and credentials

Keep two persistent directories. Mount downloads, incomplete files and watch folders at `/data`. Mount private settings, torrent state and credentials at `/config`. Keep both out of source control. The daemon needs write access to its data directories and its home at `/config/transmission-home`.

For a new installation, create private files outside this checkout. Each credentials file contains exactly two lines, the username followed by the password. Use the VPN provider's OpenVPN credentials for `openvpn_creds`. Choose separate web UI credentials for `rpc_creds`. Limit access to their owner.

```sh
chmod 600 /path/to/private/openvpn_creds /path/to/private/rpc_creds
```

## Configure Compose

The repository includes a sample `docker-compose.yml`. Adapt it locally or save the following as `compose.local.yaml` and replace the four host paths. This example uses [PIA](provider-specific.md#private-internet-access). Change the provider and profile to match your account.

```yaml
services:
  transmission:
    build: .
    image: local/transmission:test
    cap_add: [NET_ADMIN]
    devices:
      - /dev/net/tun:/dev/net/tun
    restart: unless-stopped
    ports:
      - "127.0.0.1:9091:9091"
    volumes:
      - /path/to/downloads:/data
      - /path/to/private/config:/config
    environment:
      OPENVPN_PROVIDER: PIA
      OPENVPN_CONFIG: france
      TRANSMISSION_RPC_AUTHENTICATION_REQUIRED: "true"
    secrets:
      - openvpn_creds
      - rpc_creds
secrets:
  openvpn_creds:
    file: /path/to/private/openvpn_creds
  rpc_creds:
    file: /path/to/private/rpc_creds
```

`OPENVPN_CONFIG` takes a profile name without the `.ovpn` suffix. A comma-separated list such as `france,sweden` selects a random entry at startup. Set `OPENVPN_CONFIG_SEQUENTIAL=true` to rotate through the list in order. For private profiles, use a [read-only mount](supported-providers.md#local-profiles).

## Upgrade an existing installation

1. Stop the old container before backing up `/config` and any legacy `/data/transmission-home`. Preserve the old volume mappings and Compose project name. Never run two daemons against the same state.
2. Remove `PUID=0`. The default UID and GID are both 911. For an existing data owner, specify its numeric `PUID` and `PGID`. Set `GLOBAL_APPLY_PERMISSIONS=false` to preserve existing download ownership and permissions. Ensure the selected user can write to those directories. [Review the permission defaults](config-options.md#permission-configuration-options).
3. Replace any previously committed CyberGhost key with a [fresh provider profile](provider-specific.md#cyberghost). Remove secrets from tracked files.
4. Use VPN-provided DNS or specify a resolver accessible through the tunnel. Docker's embedded DNS relay cannot serve Transmission. Check the [network requirements](vpn-networking.md).
5. Build and recreate the service. A restart alone reuses the previous image. Keep the backup until the torrent list, folders and networking are verified.

## Build and verify

Use the same Compose filename and project for each command. The following commands assume `compose.local.yaml`.

```sh
docker compose -f compose.local.yaml config --quiet
docker compose -f compose.local.yaml build --pull transmission
docker compose -f compose.local.yaml up -d --force-recreate transmission
docker compose -f compose.local.yaml ps
docker compose -f compose.local.yaml exec transmission /etc/scripts/healthcheck.sh
```

After the VPN connects, expect `VPN and Transmission are healthy`. Open [the local web UI](http://127.0.0.1:9091/transmission/web/) and verify the download paths. If the service restarts repeatedly, inspect the [startup logs](debug.md) before retrying.

For commands in the rest of the guide, set `COMPOSE_FILE=compose.local.yaml` in your shell with `export COMPOSE_FILE=compose.local.yaml` if you used that filename. The default sample needs no override.
