# Operations

## Manage restarts

Configure a Docker restart policy and leave `SELFHEAL=true` for automatic recovery. The watchdog defaults to three failed checks one minute apart. Use `SELFHEAL_START_PERIOD` for providers that need a longer initial connection. A successful first check ends the startup grace period.

To stop the service deliberately, run `docker compose stop transmission`. Start it again with `docker compose start transmission`. After changing the image or environment, recreate the container with `docker compose up -d --build --force-recreate transmission`.

## Rotate VPN endpoints

Set `OPENVPN_CONFIG` to a comma-separated list of provider profiles. Random selection is the default. With `OPENVPN_CONFIG_SEQUENTIAL=true` the next selection is recorded under `/data/openvpn`, so keep that directory persistent. Check the [provider instructions](provider-specific.md) for supported names.

## Run on a NAS

Use a Linux Docker environment with TUN support, nftables and connection tracking. Pass `NET_ADMIN` to the container. If the host supplies a TUN device, map `/dev/net/tun` into the container. Confirm that the NAS account owning the download directories has a matching [UID and GID](config-options.md#user-configuration-options). Avoid host networking.

Before an upgrade, record the current image ID and preserve the NAS deployment settings, private credentials and volume mappings. Back up the configuration while the daemon is stopped. Build from the desired commit with `--build-arg REVISION="$(git rev-parse HEAD)"` and give the image a unique tag. Use the existing Compose project or NAS container manager to recreate only the Transmission service.

Check the new container by name, replacing `transmission` with its name on the NAS.

```sh
docker inspect --format '{{.Image}} {{.State.Health.Status}} restarts={{.RestartCount}}' transmission
docker exec transmission printenv REVISION
docker exec transmission /etc/scripts/healthcheck.sh
docker exec transmission nft list table inet transmission_vpn
```

Compare the revision with the full commit ID and check that the restart count stays steady. Verify the saved torrent list and download paths. If the upgrade fails, stop the replacement before restoring the previous image and configuration. Keep the data volumes intact.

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
