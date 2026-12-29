# Troubleshoot the container

Start with the service name and Compose file used for installation. The examples use `transmission`. If you used `compose.local.yaml`, set `export COMPOSE_FILE=compose.local.yaml` first.

## Find the failing step

```sh
docker compose config --quiet
docker compose ps -a
docker compose logs --tail=100 transmission
```

If the container is running, check it directly. A healthy service prints `VPN and Transmission are healthy`.

```sh
docker compose exec transmission /etc/scripts/healthcheck.sh
docker compose exec transmission ip -brief address
docker compose exec transmission ip route
docker compose exec transmission nft list table inet transmission_vpn
```

| Symptom | What to check |
| --- | --- |
| Profile missing or invalid | Check the provider name, profile filename and read-only mount. `OPENVPN_CONFIG` omits the extension. |
| `Unknown VPN config source` | Set `VPN_CONFIG_SOURCE` to `auto`, `internal`, `external` or `custom`. See [profile selection](supported-providers.md#offline-restarts). |
| `Invalid SELFHEAL_` setting | Check the duration suffixes and retry count in the [watchdog settings](config-options.md#health-check-option). Invalid settings prevent startup. |
| `PIA failed to bind the requested port` | Check [PIA port forwarding](provider-specific.md#private-internet-access) separately from tunnel health. |
| `AUTH_FAILED` | Verify the provider's OpenVPN service credentials. Check that `openvpn_creds` contains the username first and password second. |
| `Host networking is unsupported` | Use an isolated bridge and publish only the required ports. |
| Cannot open TUN or install the VPN firewall | Check `NET_ADMIN`, `/dev/net/tun` and Linux kernel support for nftables and connection tracking. Transmission stays stopped if its rules cannot be installed. |
| `VPN tunnel address is unavailable` | Compare `/run/transmission-vpn` with `ip -brief address`. Check OpenVPN logs for disconnection or address changes. |
| `Transmission VPN firewall is missing` | Check the table above for a missing or flushed policy. Stop the affected service, remove any conflicting privileged network manager and recreate it. |
| `DNS resolution failed for Transmission` | Check `/etc/resolv.conf` and the route to the nameserver. Configure VPN DNS if only the Docker stub is present. |
| `VPN connectivity check failed` | Choose an ICMP target reachable over the VPN. A numeric IPv4 target skips the DNS check. |
| UI unavailable | Check that the published port matches the internal RPC port and that the host binding and LAN route allow the client. See [networking](vpn-networking.md#local-web-ui-and-rpc). |
| `Privoxy is not listening` or `Unexpected Privoxy user` | Check the [proxy configuration](web-proxy.md), the listening port and the service account. |
| Cannot write downloads | Check the actual UID and GID, directory ownership, permissions and parent directory traversal. Avoid recursive changes to shared data. |

## Check access without printing secrets

```sh
docker compose exec transmission id abc
docker compose exec transmission ls -ldn /config /config/transmission-home /data /data/completed
docker compose exec --user abc transmission test -w /data/completed
docker compose exec transmission cat /etc/resolv.conf
```

Adjust the paths for a custom download directory or legacy home. If the startup log reports an invalid settings file, stop the service, back up the home directory and repair the JSON or restore a known good backup. Confirm RPC authentication before exposing the UI again.

## Transmission reports “No data found!”

Leave the affected torrent stopped. Compare its saved location with the actual file path **inside the container**. Check the bind mount, filename, capitalization and read access as the daemon user. A changed mount can affect many entries at once. If only one entry fails, check whether a media manager moved or renamed its files.

If the data belongs in a separate library, leave it there. A matching filename and size alone cannot establish that the contents match. To resume seeding intentionally, point Transmission at the existing data without moving it, then verify the local data before starting the torrent. Keep the entry stopped if verification fails.

## Report a problem

Include the image revision, Docker version, host kernel, provider name, failed step and a short, redacted log excerpt. Remove passwords, keys, tokens, signed URLs and private network details. Never attach the full Compose output, environment dump, `/config` directory or an unredacted VPN profile.
