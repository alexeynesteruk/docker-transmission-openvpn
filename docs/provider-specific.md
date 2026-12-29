# Provider settings

## CyberGhost

Generate a new OpenVPN profile with CyberGhost. Keep it outside the repository and mount its directory read-only. For `OPENVPN_PROVIDER=CYBERGHOST`, the default path is `/etc/openvpn/cyberghost/default.ovpn`. Include the matching certificate and key files if your profile references them. Use your provider's OpenVPN credentials or an `openvpn_creds` Docker secret.

```yaml
volumes:
  - /path/to/private/cyberghost:/etc/openvpn/cyberghost:ro
```

The container adjusts a temporary copy for read-only mounts. Only use profiles and repositories you trust. OpenVPN profiles and provider setup scripts can run commands in the container.

## Private Internet Access

PIA downloads its OpenVPN bundle by default. To use a previously downloaded ZIP, mount the file and set `PIA_CUSTOM_BUNDLE` to its path inside the container. A missing or invalid ZIP stops startup.

The port updater uses the authenticated tunnel gateway and the PIA token API. Select a region with port forwarding and supply RPC credentials if you enable RPC authentication. Use `DISABLE_PORT_UPDATER=true` to disable automatic forwarding.

After PIA confirms the binding, the updater sets the Transmission peer port and restores its UFW rule when UFW is enabled. It renews the binding every 15 minutes and requests a fresh reservation before expiry. On a transient connection failure, the updater retries the same binding after 5, 10, 20 and 40 seconds. A failed certificate check or a rejected binding stops the updater.

If the log shows `PIA failed to bind the requested port`, check that the region supports forwarding and the tunnel is working. After correcting the cause, restart the service and look for `PIA reserved port`. A healthy VPN check alone does not confirm port forwarding.

### Check PIA forwarding

With RPC and automatic forwarding enabled, check the updater process and the latest messages for the running Compose service.

```sh
docker compose exec -T transmission sh -ec '
  pid=$(cat /run/transmission-port-updater.pid)
  cat "/proc/$pid/comm"
'
docker compose logs --no-log-prefix transmission 2>&1 |
  grep -E 'PIA reserved port|Retrying PIA port binding|PIA failed to bind|Transmission RPC did not become ready' |
  tail -n 10
```

The first command should print `update-port.sh`. A missing PID file, missing process or different process name means the expected updater is absent. An earlier reservation message can still appear in the logs.

Compare the latest `PIA reserved port` **since the current connection started** with the peer port in Transmission's network settings. A new reservation can change the number. Successful renewals of the same binding are silent. Check for errors before restarting the service.

The peer port belongs to the VPN connection. Leave that port unpublished on the host and router. The web UI and RPC use a [separate port](vpn-networking.md#local-web-ui-and-rpc).

## VyprVPN

Profiles come from the external config repository. Set `OPENVPN_CONFIG` to a profile name such as `United Kingdom`. An omitted name selects a random profile if the provider has no default. Legacy names ending in `-128` or `-256` fall back to the matching unsuffixed profile.

## NordVPN

Use NordVPN service credentials for OpenVPN. The default protocol is UDP. Unrecognized filters, empty recommendations and invalid downloads stop startup. Set `NORDVPN_SERVER` to a full NordVPN server name to bypass recommendations.

| Variable | Selection | Example |
| --- | --- | --- |
| `NORDVPN_COUNTRY` | Two-letter country code | `US` |
| `NORDVPN_CATEGORY` | Server group title or identifier | `legacy_p2p` |
| `NORDVPN_PROTOCOL` | Transport | `udp` or `tcp` |
| `NORDVPN_SERVER` | Explicit hostname | `sg460.nordvpn.com` |

The optional `NORDVPN_TESTS` presets override recommendation filters for diagnostics. Preset 1 selects unrestricted UDP, 2 selects TCP in Estonia, 3 adds the obfuscated server group to preset 2, and 4 uses US TCP with an explicit server if supplied. Remove this variable after testing.

## OVPN

The external selection script uses the [OVPN profile names](https://github.com/haugene/vpn-configs-contrib/tree/main/openvpn/ovpn).

| Variable           | Function                                                                                                                                                            | Example                       |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| `OVPN_PROTOCOL`  | Specifies either TCP or UDP selection                                                  | `OVPN_PROTOCOL=udp`          |
| `OVPN_COUNTRY` | Specifies the country to connect to. | `OVPN_COUNTRY=us` |
| `OVPN_CITY` | Specifies the city to connect to. | `OVPN_CITY=chicago` |
| `OVPN_CONNECTION` | Uses either standard or multihop VPN connections.  Use a protocol available for the requested city. | `OVPN_CONNECTION=multihop`        |

Set all four OVPN variables together or specify `OPENVPN_CONFIG` directly. If neither is provided, the external repository supplies a default profile. Some profiles require IPv6.

## NJAL.LA

Enable IPv6 on the Docker network if your profile needs it. Use the [custom provider mount](supported-providers.md#local-profiles) and add this setting to the service.

```yaml
sysctls:
  net.ipv6.conf.all.disable_ipv6: "0"
```

The VPN must carry IPv6 to reach IPv6-only destinations. Direct IPv6 fallback stays blocked.

## Proton VPN

Download a P2P-capable OpenVPN profile for your account and follow the [local profile instructions](supported-providers.md#local-profiles). Use Proton's OpenVPN service credentials. For a profile named `node-example.protonvpn.udp.ovpn`, select `OPENVPN_PROVIDER=CUSTOM` and `OPENVPN_CONFIG=node-example.protonvpn.udp`.

For NAT-PMP forwarding, select a compatible paid plan and server, append `+pmp` to the OpenVPN username and review the [provider port updater](https://github.com/haugene/vpn-configs-contrib/blob/main/openvpn/protonvpn/update-port.sh) before use. Mount the trusted executable as `/etc/openvpn/custom/update-port.sh` alongside the profile. Provider scripts run as root. The image includes `natpmpc`.
