# Frequently asked questions

## Why does the UI work when the VPN is down?

Local RPC replies are allowed so you can inspect Transmission. A working UI does not establish that trackers or peers are reachable. The kernel drops direct outbound traffic while the watchdog handles recovery. See [verification commands](vpn-networking.md#verify-the-running-service).

## Why is the web UI unreachable?

The sample binds only to the Docker host's loopback address. Connect to `http://127.0.0.1:9091/transmission/web/` on that host or use an [SSH tunnel](vpn-networking.md#local-web-ui-and-rpc). If you changed `TRANSMISSION_RPC_PORT`, update the container side of the port mapping too.

## How do I enable RPC authentication?

Set `TRANSMISSION_RPC_AUTHENTICATION_REQUIRED=true` and mount the two-line `rpc_creds` secret from the [Compose example](run-container.md#configure-compose). The first line is the username and the second is the password. The secret supplies credentials but does not enable authentication by itself.

Alternatively, use `TRANSMISSION_RPC_USERNAME` and `TRANSMISSION_RPC_PASSWORD`. Environment variables can be visible through Docker inspection. Compose interprets dollar signs in interpolated values. Use `$$` for a literal dollar sign or supply a secret file.

## How can I confirm that fallback traffic is blocked?

Run the [isolated outage tests](vpn-networking.md#verify-the-running-service). They connect two temporary containers over OpenVPN, verify a working direct route with a control user and try that route under the protected account. These tests use an internal Docker network and temporary certificates. They do not require a provider account.

## Why is DNS working in a shell but failing in Transmission?

The default Docker shell runs as root, which needs ordinary connectivity to establish OpenVPN. Transmission and Privoxy cannot forward DNS via Docker's loopback stub. Use a DNS server reachable over the tunnel. Test a hostname under the same account with `docker compose exec --user abc transmission getent ahostsv4 example.org`.

## What causes a routing error?

For `RTNETLINK answers: File exists`, remove overlapping or duplicate `LOCAL_NETWORK` entries. For `Invalid argument`, check that you supplied a network prefix such as `192.168.1.0/24` instead of a host address such as `192.168.1.17/24`. Use the smallest subnet your clients require.

## What happens after a connection failure?

The default profile adjustments set `ping 10` and `ping-exit 60`. Provider options can change these timers. The watchdog independently stops the container after three consecutive failed checks by default. Docker needs a restart policy such as `unless-stopped` or `always` to recover automatically. The firewall continues to protect traffic when the watchdog is disabled.

## How do I supply a VPN credentials file?

Use the two-line [Compose secret](run-container.md#configure-compose) named `openvpn_creds`. You can also mount an existing private file at `/config/openvpn-credentials.txt` and omit both VPN username and password environment variables. Keep credentials outside Git and restrict file access.

## What does AUTH_FAILED mean?

The VPN server rejected authentication. Check that the provider accepts those credentials for OpenVPN, verify the profile and account status, and try another supported endpoint. Some providers issue separate service credentials. Contact the provider if valid credentials fail across endpoints.

## Where are settings and torrents stored?

The default home is `/config/transmission-home`. Existing setups with `/data/transmission-home/settings.json` can use the legacy location when the new home lacks settings. Stop the service and back up both volumes before migrating. Environment overrides take precedence over matching saved settings on startup.

## Why does Transmission report too many open files?

Every peer connection and open data, resume or log file uses a descriptor. To inspect the daemon's actual limits, run the following command.

```sh
docker compose exec transmission sh -c 'grep "Max open files" /proc/$(pidof transmission-daemon)/limits'
```

The service raises the soft limit at startup. Check whether [OPEN_FILES_LIMIT](config-options.md#open-file-limit) restricts it. If the hard ceiling is too low, adjust `ulimits.nofile` on the Compose service and recreate the container. Choose limits supported by your host.

```yaml
ulimits:
  nofile:
    soft: 65536
    hard: 65536
```
