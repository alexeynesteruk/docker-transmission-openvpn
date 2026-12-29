# Operations

## Manage restarts

Configure a Docker restart policy and leave `SELFHEAL=true` for automatic recovery. The watchdog defaults to three failed checks one minute apart. Use `SELFHEAL_START_PERIOD` for providers that need a longer initial connection. A successful first check ends the startup grace period.

To stop the service deliberately, run `docker compose stop transmission`. Start it again with `docker compose start transmission`. After changing the image or environment, recreate the container with `docker compose up -d --build --force-recreate transmission`.

## Rotate VPN endpoints

Set `OPENVPN_CONFIG` to a comma-separated list of provider profiles. Random selection is the default. With `OPENVPN_CONFIG_SEQUENTIAL=true` the next selection is recorded under `/data/openvpn`, so keep that directory persistent. Check the [provider instructions](provider-specific.md) for supported names.

## Run on a NAS

The image built from this repository requires a private Docker network namespace, `NET_ADMIN`, TUN, nftables and connection tracking. Map `/dev/net/tun` if the host supplies it. Confirm the [UID and GID](config-options.md#user-configuration-options) of the account that owns the downloads.

**Check the host kernel before replacing a working installation.** Some NAS kernels, including older Synology DSM kernels, lack the nftables features used by the [VPN firewall](config-options.md#vpn-kill-switch). Installing the `nft` command in the image cannot add kernel support. Use a compatible Linux host or VM. If your installation already uses a custom firewall build, preserve its build files and use its own firewall checks. This repository provides no automatic fallback to legacy iptables.

### Preserve the queue

1. Record the current image ID, tag, Compose project, volume mappings and download paths. Save the deployment settings and credentials privately.
2. Build from a clean checkout with `--build-arg REVISION="$(git rev-parse HEAD)"` and a unique tag. Keep the previous image locally. Use [isolated tests](vpn-networking.md#verify-the-running-service) for outage checks. A second live VPN session can displace the first.
3. Stop the old daemon cleanly. Back up `/config` and any legacy `/data/transmission-home`, including the `torrents` and `resume` directories. A state backup does not include media on separate mounts.
4. Recreate only the Transmission service in the existing project. Keep any retired stack and its startup tasks disabled. Two daemons must never share the same queue or downloads.

### Verify the replacement

For the image built from this repository, replace `transmission` with the actual container name.

```sh
docker inspect --format '{{.Image}} {{.State.Health.Status}} restarts={{.RestartCount}}' transmission
docker exec transmission printenv REVISION
docker exec transmission /etc/scripts/healthcheck.sh
docker exec transmission nft list table inet transmission_vpn
```

Compare the revision with the [intended build](maintenance.md#when-the-revisions-differ). Check that the container stays healthy across multiple checks and the restart count stays steady. If you use PIA, [check forwarding separately](provider-specific.md#check-pia-forwarding).

Compare the queue and saved locations with the pre-upgrade record. Check access as the daemon user. If a single entry reports [missing data](debug.md#transmission-reports-no-data-found), keep it stopped while you check its path.

### Roll back an upgrade

Stop the replacement and save the current state before restoring the previous image and deployment settings. Keep the data mounts intact. Restoring an old queue can discard newer progress, so use the saved state only if the current state is damaged or incompatible. Repeat the firewall, health and queue checks after rollback.

## Podman prerequisites

Use a private Linux network namespace and pass `NET_ADMIN` for routes and nftables. Allow `NET_RAW` for the health probe and `MKNOD` if the container creates its own TUN device. The runtime also needs to support dropping privileges before starting Transmission. Check the [network policy](vpn-networking.md) after startup.

## Connect another local application

Place the client on the same private Docker bridge and connect to `transmission:9091`. Use independent RPC credentials and grant access to the RPC secret only. Avoid mounting the entire configuration volume into another service.

Sharing the VPN network namespace does not extend the [kill switch](config-options.md#vpn-kill-switch) to applications with unrelated UIDs. A sidecar can reach the ordinary network during a VPN outage. Give it separate firewall controls if it needs the same guarantee. The [RSS plugin](rss-plugin.md) is a separate client. [Privoxy](web-proxy.md) runs inside the protected container.

## Use systemd with Compose

On Linux hosts managed by systemd, an optional unit can bring up the Compose project at boot. This example uses an existing image and the configured Docker restart policy. Build the image first, replace the working directory and set the correct Compose filename.

```ini
[Unit]
Description=Transmission with OpenVPN
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/srv/docker-transmission-openvpn
ExecStart=/usr/bin/docker compose -f compose.local.yaml up -d --no-build
ExecStop=/usr/bin/docker compose -f compose.local.yaml stop

[Install]
WantedBy=multi-user.target
```

Save the unit as `/etc/systemd/system/transmission-openvpn.service`. Run `sudo systemctl daemon-reload` followed by `sudo systemctl enable --now transmission-openvpn.service`.
