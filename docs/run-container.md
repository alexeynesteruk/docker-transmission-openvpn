# Install and upgrade

Run these commands from the root of this fork. Use a Linux Docker engine with the Compose plugin, a private bridge network, `NET_ADMIN`, `/dev/net/tun`, nftables and connection tracking. Docker Desktop needs a Linux VM with these features. Host networking is unsupported.

## Prepare the volumes and credentials

Keep two persistent directories. Mount downloads, incomplete files and watch folders at `/data`. Mount private settings, torrent state and credentials at `/config`. Keep both out of source control. The daemon needs write access to its data directories and its home at `/config/transmission-home`.

For a new installation, create private files outside this checkout. Each credentials file contains exactly two lines, the username followed by the password. Use the VPN provider's OpenVPN credentials for `openvpn_creds`. Choose separate web UI credentials for `rpc_creds`. Limit access to their owner.

```sh
chmod 600 /path/to/private/openvpn_creds /path/to/private/rpc_creds
```

## Configure Compose

Save the following as `compose.local.yaml` in the repository root and replace the four host paths. Git and the Docker build exclude this filename. The tracked `docker-compose.yml` is a separate example with placeholder credentials. Keep real credentials in private files. This guide uses [PIA](provider-specific.md#private-internet-access). Change the provider and profile to match your account.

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

Use the same Compose filename and project for each command. The following commands assume `compose.local.yaml` and a clean checkout. Check `git status` first. A revision label records the commit, so uncommitted changes would make it harder to reproduce the image.

```sh
git status --short --branch
export COMPOSE_FILE=compose.local.yaml
docker compose config --quiet
docker compose build --pull --build-arg REVISION="$(git rev-parse HEAD)" transmission
docker compose up -d --no-build --force-recreate --wait --wait-timeout 180 transmission
docker compose ps
docker compose exec transmission /etc/scripts/healthcheck.sh
```

After the VPN connects, expect `VPN and Transmission are healthy`. Open [the local web UI](http://127.0.0.1:9091/transmission/web/) and verify the download paths. If the service restarts repeatedly, inspect the [startup logs](debug.md) before retrying.

## Verify the deployed revision

Run both commands from the same checkout and shell. In a new shell, set `export COMPOSE_FILE=compose.local.yaml` again if you used the private example.

```sh
git rev-parse HEAD
docker compose exec -T transmission printenv REVISION
```

The hashes should match if the service was just built from this checkout. An empty value means the image has no recorded revision. If the values differ, check the Compose project, the image tag and when the container was recreated. The revision identifies the source used for the build. Use the [network checks](vpn-networking.md#verify-the-running-service) to verify the VPN separately.
