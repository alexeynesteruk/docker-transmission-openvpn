# VPN and networking

## What the firewall protects

OpenVPN connects first. Once the tunnel has an address and routes, the startup hook installs an nftables policy for Transmission and optional Privoxy before launching them. The policy matches the user's sockets and the kernel index of the VPN interface. If installation fails, the daemon stays stopped.

| Situation | Expected behavior |
| --- | --- |
| Waiting for OpenVPN | Transmission has not started. |
| VPN connected | Peers, trackers and DNS can use the VPN. Ordinary outbound paths are blocked. |
| A route switches to Ethernet | The kernel drops packets on that path, including traffic from existing outbound sessions. |
| VPN link goes down | The local UI may still answer. Direct internet access stays blocked even with `SELFHEAL=false`. |
| OpenVPN shuts down normally | Its teardown hook stops Transmission and Privoxy before restoring DNS. |
| VPN reconnects | The firewall rules are replaced atomically for the current interface before transfers resume. |

The policy applies to IPv4 and IPv6. Root processes such as OpenVPN need the normal network to connect to the provider. Separate containers, provider setup and custom scripts running as root are outside this protection. See [firewall configuration](config-options.md#vpn-kill-switch).

## Verify the running service

Run these commands against the `transmission` Compose service after startup.

```sh
docker compose exec transmission /etc/scripts/healthcheck.sh
docker compose exec transmission cat /run/transmission-vpn
docker compose exec transmission nft list table inet transmission_vpn
docker compose exec transmission ip route
```

The state file lists the tunnel device, assigned IPv4 address and RPC port or `disabled`. Check that the firewall has a rule for the daemon UID, a rule matching the tunnel and a final drop counter. A successful request from a root shell alone cannot verify Transmission's restrictions.

For a reproducible outage check without interrupting a running service, run these commands in the source checkout. The scripts create isolated containers with temporary keys, compare restricted sockets with a reachable control route, and remove the test resources afterward.

```sh
docker build -t local/transmission:test .
bash tests/smoke.sh
bash tests/smoke.sh local/transmission:test pull
```

## Local web UI and RPC

The sample publishes `127.0.0.1:9091` on the Docker host. The UI path is `/transmission/web/` and the RPC path is `/transmission/rpc/`. For remote administration, keep the loopback binding and forward the port over SSH.

```sh
ssh -N -L 9091:127.0.0.1:9091 user@docker-host
```

For direct LAN access, enable RPC authentication, bind the published port to the host's private address, and set `LOCAL_NETWORK` to the narrow subnet that needs a return route, such as `192.168.1.0/24`. Restrict inbound connections with the host firewall. Only established replies on the configured UI and proxy ports can use approved local addresses outside the VPN. A LAN route grants no general outbound access.

## DNS and recovery

Leave `PEER_DNS=true` and `PEER_DNS_PIN_ROUTES=true` to use pushed resolvers. If the provider sends none, choose a suitable `OVERRIDE_DNS_1`. A resolver used to bootstrap a hostname-based VPN profile must also work before the tunnel opens. The firewall blocks forwarding through Docker's `127.0.0.11` stub for the protected users.

By default the watchdog requests shutdown after three consecutive failed checks. Docker restarts the service if a restart policy is configured. Docker's unhealthy status alone does not trigger a restart. Choose a [health check target](config-options.md#health-check-option) that answers ICMP through the tunnel.
