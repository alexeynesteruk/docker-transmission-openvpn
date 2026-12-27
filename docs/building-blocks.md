# How the image works

## Starting OpenVPN

The image combines Transmission 4.1.5 on Ubuntu 26.04 with OpenVPN, nftables and optional Privoxy. Docker starts `dumb-init` as PID 1. The entry point `openvpn/start.sh` checks the network namespace, prepares the tunnel device and selects a [provider profile](supported-providers.md).

Provider scripts can fetch profiles at startup. A custom profile may contain private keys. Keep it outside the build context and mount the directory read-only. Use only trusted sources because OpenVPN profiles and provider hooks can execute commands.

The entry point prepares the profile, writes credentials privately and saves selected environment variables for the OpenVPN hooks. It sets local routes, configures optional inbound UFW rules, starts the watchdog when enabled and runs OpenVPN.

## Starting Transmission

After OpenVPN installs routes, `openvpn/tunnelUp.sh` applies the provider's DNS settings and calls `transmission/start.sh`.

1. Verify the active tunnel address and select it for the IPv4 peer listener. IPv6 peers bind to the VPN IPv6 address when present and loopback otherwise.
2. Apply [settings overrides](config-options.md#transmission-configuration-options) to the persistent settings file, select the UI and prepare the configured user and directories.
3. Install the [VPN kill switch](config-options.md#vpn-kill-switch) with `transmission/firewall.sh`. A single nftables transaction covers IPv4 and IPv6. The daemon starts without Linux capabilities and cannot regain privileges through executable files.
4. Record the tunnel and RPC port for the health check. Start a supported provider's port updater if enabled. The tunnel hook starts Privoxy when requested.

A forwarded peer port belongs at the VPN provider. Opening a router port on the home network cannot enable inbound peers on the VPN provider's public address.

## Health and teardown

Docker and the optional watchdog run `scripts/healthcheck.sh`. It checks the service processes, RPC listener, active tunnel address, daemon UID and firewall policy, then probes connectivity through the VPN. With a hostname target, DNS resolution runs under Transmission's restricted UID.

The firewall acts on each packet independently of the check interval. Normal OpenVPN shutdown calls `openvpn/tunnelDown.sh` through `--route-pre-down`. It stops the port updater, Transmission and Privoxy, then restores the previous DNS configuration. The nftables policy remains installed until it is replaced at reconnect or the container's network namespace disappears.
