# Configuration options

## Provider and credentials

Set `OPENVPN_PROVIDER` to a [provider identifier](supported-providers.md) or use `CUSTOM` for a local profile. A trusted `OPENVPN_CONFIG_URL` can supply a profile without a provider. Keep signed URLs private.

Use the [two-line secrets in the Compose example](run-container.md#configure-compose) for VPN and RPC credentials. You can instead set `OPENVPN_USERNAME` and `OPENVPN_PASSWORD` as environment variables. With both omitted, the service can use an existing private `/config/openvpn-credentials.txt` file. The `openvpn_creds` secret takes precedence.

## Network configuration options

| Variable            | Function                                                                                            | Example                                                                                                        |
| ------------------- | --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `OPENVPN_CONFIG`    | Choose a profile without the .ovpn suffix. Separate multiple choices with commas.                                                            | `OPENVPN_CONFIG=UK Southampton`                                                                                |
| `OPENVPN_OPTS`      | Will be passed to OpenVPN on startup                                                                | See [OpenVPN doc](https://openvpn.net/index.php/open-source/documentation/manuals/65-openvpn-20x-manpage.html) |
| `LOCAL_NETWORK`     | Sets the local network that should have access. Accepts comma separated list.                       | `LOCAL_NETWORK=192.168.0.0/24`                                                                                 |
| `CREATE_TUN_DEVICE` | Creates /dev/net/tun device inside the container, mitigates the need to mount the device from the host | `CREATE_TUN_DEVICE=true`                                                                                       |
| `PEER_DNS`          | Use the DNS provided by OpenVPN. Transmission can only query resolvers routed over the tunnel. | `PEER_DNS=true` |
| `PEER_DNS_PIN_ROUTES` | Controls whether to force traffic to peer DNS through the OpenVPN tunnel. | To disable this default, set `PEER_DNS_PIN_ROUTES=false`. |
| `OPENVPN_CONFIG_SEQUENTIAL` | Rotate multiple profiles across starts instead of choosing randomly. | `OPENVPN_CONFIG_SEQUENTIAL=true` |
| `OVERRIDE_DNS` | Use a specific resolver even if the VPN pushes DNS. Number multiple entries with `_1`, `_2` and so on. | `OVERRIDE_DNS_1=10.0.0.53` |
| `CONFIG_MOD_RESOLV_CONF_SCRIPTS` | Remove incompatible provider calls to `/etc/openvpn/update-resolv-conf`. Set to 0 to keep them. | `CONFIG_MOD_RESOLV_CONF_SCRIPTS=1` |

## Timezone option

Set a custom timezone in tz database format. Look [here](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones) for a list of valid timezones. Defaults to UTC.

| Variable | Function     | Example  |
| -------- | ------------ | -------- |
| `TZ`     | Set Timezone | `TZ=UTC` |

## VPN kill switch

The route-up hook installs a mandatory nftables policy before launching Transmission. The kernel matches the socket owner's UID and the VPN interface index for IPv4 and IPv6. If the tunnel drops, the index disappears, or a route switches to Ethernet, the kernel drops traffic immediately, including packets from existing outbound connections. The rules stay in place during shutdown. Reconnecting replaces them atomically. If the policy cannot be installed, Transmission stays stopped.

Use Linux containers with their own network namespace, `NET_ADMIN`, TUN, nftables and connection tracking. Avoid host networking and sharing the namespace with privileged containers. OpenVPN and provider setup need ordinary network access. The policy covers Transmission and, when enabled, Privoxy. It does not protect unrelated processes, sidecars or custom root scripts.

* Only replies to incoming TCP requests on the configured RPC and proxy ports can leave outside the tunnel. Reply destinations are limited to IPv4 loopback, RFC 1918 addresses, IPv6 loopback, link-local and unique local IPv6 addresses. Publish ports only to trusted clients. `LOCAL_NETWORK` adds routes and does not create a general outbound exception.
* Leave `PEER_DNS=true` when the provider pushes DNS. If it does not, choose a resolver accessible **through the tunnel** with `OVERRIDE_DNS_1`. Docker's `127.0.0.11` stub and direct LAN DNS are blocked for both protected services. The initial provider lookup happens before the VPN connects, so an override used at startup must also work then.
* Inspect the active policy with `docker compose exec transmission nft list table inet transmission_vpn`. The drop counter includes blocked fallback attempts. A shell running as root has different permissions from the daemon.

## Firewall configuration options

UFW is an optional inbound firewall. The VPN kill switch works independently of UFW and `DROP_DEFAULT_ROUTE`. UFW permits incoming peer traffic and limits RPC access to the configured local networks and Docker gateway.

If TRANSMISSION_PEER_PORT_RANDOM_ON_START is enabled then it allows traffic to the range of peer ports defined by TRANSMISSION_PEER_PORT_RANDOM_HIGH and TRANSMISSION_PEER_PORT_RANDOM_LOW.

| Variable                      | Function                                                                                                                    | Example                            |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| `ENABLE_UFW`                  | Enables the firewall                                                                                                        | `ENABLE_UFW=true`                  |
| `UFW_ALLOW_GW_NET`            | Allows the gateway network through the firewall. Off defaults to only allowing the gateway.                                 | `UFW_ALLOW_GW_NET=true`            |
| `UFW_EXTRA_PORTS`             | Allows the comma separated list of ports through the firewall. Respects UFW_ALLOW_GW_NET.                                   | `UFW_EXTRA_PORTS=9910,23561,443`   |
| `UFW_DISABLE_IPTABLES_REJECT` | Prevents the use of `REJECT` in the `iptables` rules, for hosts without the `ipt_REJECT` module (such as the Synology NAS). | `UFW_DISABLE_IPTABLES_REJECT=true` |

## Health check option

Docker checks the container every minute. The check verifies the processes, Transmission user, firewall rules, tunnel address and enabled RPC listener. It resolves the host as the restricted user and pings it through the VPN. Choose a host that answers ICMP over the tunnel. A numeric IPv4 address skips DNS verification.

By default `SELFHEAL=true` stops the container after three consecutive failures. Use a Docker restart policy for automatic recovery. The example Compose file uses `restart: always`. Setting `SELFHEAL=false` leaves the firewall active. Defaults are `SELFHEAL_INTERVAL=1m`, `SELFHEAL_TIMEOUT=30s`, `SELFHEAL_START_PERIOD=0s` and `SELFHEAL_RETRIES=3`.

| Variable            | Function                                                           | Example      |
| ------------------- | ------------------------------------------------------------------ | ------------ |
| `HEALTH_CHECK_HOST` | this host is pinged to check if the network connection still works | `google.com` |

## Permission configuration options

With an explicit `PUID`, startup applies ownership and permissions recursively to configured download, watch and incomplete directories unless `GLOBAL_APPLY_PERMISSIONS=false`. Without an explicit `PUID`, startup preserves existing data directories and creates missing ones for UID 911. Set `GLOBAL_APPLY_PERMISSIONS=true` to opt into recursive changes. Use dedicated directories and check their contents first.

| Variable                   | Function                               | Example                          |
| -------------------------- | -------------------------------------- | -------------------------------- |
| `GLOBAL_APPLY_PERMISSIONS` | Disable setting of default permissions | `GLOBAL_APPLY_PERMISSIONS=false` |

## Alternative Web UIs

Set `TRANSMISSION_WEB_UI` to select one of the bundled interfaces. Leave the variable unset for the stock UI.

| Value | Interface |
| --- | --- |
| `combustion` | [Combustion](https://github.com/Secretmapper/combustion) |
| `kettu` | [Kettu](https://github.com/endor/kettu) |
| `transmission-web-control` | [Transmission Web Control](https://github.com/ronggang/transmission-web-control/) |
| `flood-for-transmission` | [Flood](https://github.com/johman10/flood-for-transmission) |
| `shift` | [Shift](https://github.com/killemov/Shift) |
| `transmissionic` | [Transmissionic](https://github.com/6c65726f79/Transmissionic) |

## User configuration options

Transmission runs as UID and GID 911 by default, with no Linux capabilities. UID 0 is rejected because OpenVPN needs independent access to the network. When upgrading an existing installation, ensure the selected user can traverse the config volume and write to download directories. To use an existing owner without changing permissions recursively, set `PUID`, `PGID` and `GLOBAL_APPLY_PERMISSIONS=false`.

| Variable | Function                                    | Example     |
| -------- | ------------------------------------------- | ----------- |
| `PUID`   | Sets the user id who will run transmission  | `PUID=1003` |
| `PGID`   | Sets the group id for the transmission user | `PGID=1003` |

## Transmission configuration options

In previous versions of this container the settings were not persistent but was generated from environment variables on container startup.
This had the benefit of being very explicit and reproducable but you had to provide Transmission config as environment variables if you
wanted them to stay that way between container restarts. This felt cumbersome to many.

As of version 4.2 this is no longer true. Settings are now persisted in the `/config/transmission-home` folder in the container and as
long as you mount `/config` you should be able to configure Transmission using the UI as you normally would.
If you are using the container from earlier versions and have not changed the location of transmission-home to /config, you will see a warning message that the default has changed.
You can manually move the folder to your /config volume directory after stopping the container and adding the /config mount to your container setup (compose/run etc).

You may still override Transmission options by setting environment variables if that's your thing.
The variables are named after the transmission config they target but are prefixed with `TRANSMISSION_`, capitalized, and `-` is converted to `_`.

For example:

| Transmission variable name   | Environment variable name                 |
|------------------------------|-------------------------------------------|
| `speed-limit-up`             | `TRANSMISSION_SPEED_LIMIT_UP`             |
| `speed-limit-up-enabled`     | `TRANSMISSION_SPEED_LIMIT_UP_ENABLED`     |
| `ratio-limit`                | `TRANSMISSION_RATIO_LIMIT`                |
| `ratio-limit-enabled`        | `TRANSMISSION_RATIO_LIMIT_ENABLED`        |

A full list of variables can be found in the Transmission documentation [here](https://github.com/transmission/transmission/blob/main/docs/Editing-Configuration-Files.md#options).

Startup logs list the overridden setting names and omit their values. Directory settings saved in the UI persist unless you set the corresponding environment variable. Provide writable directories for custom locations. An unreadable or corrupt settings file stops startup. Repair it or move it aside to regenerate the defaults, then check authentication before restarting.

For boolean Transmission settings use true/false, yes/no, on/off or 1/0. A leading zero makes `TRANSMISSION_UMASK` octal. For example, `022` and decimal `18` are equivalent.

PS: `TRANSMISSION_BIND_ADDRESS_IPV4` will automatically be overridden to the IP assigned to your OpenVPN tunnel interface.
The IPv6 peer bind address uses the VPN IPv6 address when available and loopback otherwise. For an IPv4-only VPN, disable IPv6 on the container network if other services could use a separate IPv6 route.

## Dropping the default route (advanced)

Some VPNs leave the original default route in place. The mandatory firewall blocks Transmission from using it for outbound connections.

To drop the default route set the environment variable `DROP_DEFAULT_ROUTE` to `true`.

Removing this route can interfere with VPN reconnection and local access. Check routing with `ip route` in a running container.

## Open file limit

By default the daemon raises its soft file descriptor limit to the hard limit set by the container runtime. Use a positive integer such as `OPEN_FILES_LIMIT=4096` to specify the soft limit. Invalid values and requests above the hard limit fall back to the runtime ceiling. The hard limit stays unchanged. See [file descriptor troubleshooting](faq.md#why-does-transmission-report-too-many-open-files).

## Logging

| Variable | Behavior |
| --- | --- |
| `LOG_TO_STDOUT` | Set to `true` to send Transmission logs to Docker. The default file is `$TRANSMISSION_HOME/transmission.log`. |
| `TRANSMISSION_LOG_LEVEL` | Pass `critical`, `error`, `warn`, `info`, `debug` or `trace` to Transmission. If unset the daemon uses its configured level. |
| `CONFIG_MOD_VERBOSITY` | The OpenVPN profile modifier defaults to `3`. Use `1` through `9` for an explicit level or `0` to preserve the profile's value. Higher numbers are capped at 9. |

Higher logging levels can include private network and transfer details. Redact logs before sharing.

## Custom scripts

If you ever need to run custom code before or after Transmission is executed or stopped, you can use the custom scripts feature.
Custom scripts are located in the /scripts directory which is empty by default.
To enable this feature, you'll need to mount the /scripts directory.

Once /scripts is mounted you'll need to write your custom code in the following bash shell scripts:

| Script                              | Function                                                     |
| ----------------------------------- | ------------------------------------------------------------ |
| /scripts/openvpn-pre-start.sh       | This shell script will be executed before openvpn start      |
| /scripts/openvpn-post-config.sh     | This shell script will be executed after openvpn config      |
| /scripts/transmission-pre-start.sh  | This shell script will be executed before transmission start |
| /scripts/transmission-post-start.sh | This shell script will be executed after transmission start  |
| /scripts/routes-post-start.sh       | This shell script will be executed after routes are added    |
| /scripts/transmission-pre-stop.sh   | This shell script will be executed before transmission stop  |
| /scripts/transmission-post-stop.sh  | This shell script will be executed after transmission stop   |

Don't forget to include the #!/bin/bash shebang and to make the scripts executable using chmod a+x

## Debugging

By default, commands are not echoed to stdout before being processed. Set `DEBUG=true` to trace startup steps. Credential handling disables tracing. Check logs for sensitive information before sharing them.

| Variable                              | Function |Example|
| ----------------------------------- | ------------------------------------------------------------ | ------------------------------------------------------------ |
|DEBUG|Trace startup commands.|DEBUG=true|
