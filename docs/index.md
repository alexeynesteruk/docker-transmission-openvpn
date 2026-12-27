# Transmission with OpenVPN

This fork runs Transmission 4.1.5 behind OpenVPN in a Linux container. Build the image from this repository to get its mandatory IPv4 and IPv6 firewall. The upstream Docker Hub image follows a different release process.

## Start here

1. [Install or upgrade](run-container.md) with Docker Compose. Existing users should check volume permissions, credentials and DNS before replacing the container.
2. Choose a [supported provider](supported-providers.md) and review its [profile requirements](provider-specific.md).
3. [Verify the VPN and firewall](vpn-networking.md) before starting transfers.

**Upgrading a CyberGhost setup?** Replace any client key from older revisions of this fork. See the [private profile instructions](provider-specific.md#cyberghost).

## During an outage

A responsive web UI can coexist with a disconnected VPN. The firewall immediately blocks outbound traffic that would use an ordinary network interface. The health check reports the fault, and the watchdog can stop the container so Docker restarts it. [Troubleshoot a failed check](debug.md) before changing routes or DNS.

## Reference

- [Configuration and defaults](config-options.md)
- [Container startup and shutdown](building-blocks.md)
- [Fork maintenance and verification](maintenance.md)
- [Common questions](faq.md) and [operations](tips-tricks.md)
- [Privoxy](web-proxy.md) and the separate [RSS plugin](rss-plugin.md)
