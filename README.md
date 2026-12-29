# Transmission with OpenVPN

Transmission starts after OpenVPN connects. A mandatory kernel firewall limits
outbound traffic from Transmission and the optional Privoxy proxy to the VPN.
If the tunnel or route fails, the local UI can keep responding while internet
traffic is blocked. The watchdog handles recovery separately.

**Upgrading this fork** requires a private Docker network namespace, `NET_ADMIN`,
TUN and Linux nftables support. Transmission runs as UID/GID `911:911` by default.
Set a nonzero `PUID` and a suitable `PGID` for existing data, or grant the default
user write access. See [firewall and DNS requirements](docs/config-options.md#vpn-kill-switch)
before upgrading. Rebuild and recreate the container to apply the changes.

## Get started

Follow the [installation and upgrade guide](docs/run-container.md) for a complete Compose example with private credentials. After startup, use the [verification guide](docs/vpn-networking.md) to check the firewall and open the local UI. If startup fails, see [troubleshooting](docs/debug.md).

## What changed in this fork

The [v5.5.2 upstream merge](https://github.com/alexeynesteruk/docker-transmission-openvpn/commit/c7f211400f67352e777f20a58188b06052d60ead) brings the parent’s `master` history through `1bf10174f` into this fork. The local build uses Transmission 4.1.5 on Ubuntu 26.04 and keeps the VPN firewall and watchdog.

| If you need to… | Start here |
| --- | --- |
| Check whether GitHub has all parent commits | [Compare the fork with upstream](docs/maintenance.md#compare-the-fork-with-upstream) |
| Confirm which build is running | [Verify the deployed revision](docs/run-container.md#verify-the-deployed-revision) |
| Upgrade a NAS and keep the existing queue | [Check host support, mounts and rollback](docs/tips-tricks.md#run-on-a-nas) |
| Check the PIA updater and assigned peer port | [Check PIA forwarding](docs/provider-specific.md#check-pia-forwarding) |
| Check what happens during a VPN outage | [Run isolated outage tests](docs/vpn-networking.md#verify-the-running-service) |
| Configure Transmissionic, logs or file limits | [Configuration options](docs/config-options.md#alternative-web-uis) |
| Start after a provider repository outage | [Offline profiles](docs/supported-providers.md#offline-restarts) |

**CyberGhost users** must revoke any key distributed with older revisions of this fork and [mount a fresh profile](docs/provider-specific.md#cyberghost). Removing the profile from the current checkout leaves earlier commits accessible.

- [Provider list](docs/supported-providers.md) and [provider settings](docs/provider-specific.md)
- [Configuration reference](docs/config-options.md) and [common questions](docs/faq.md)
- [Container lifecycle](docs/building-blocks.md) and [operations](docs/tips-tricks.md)
- [Upstream comparison and PR recommendations](UPSTREAM_REVIEW.md)

## Build and test this fork

Build locally to use the changes in this repository. The published `haugene` images follow the upstream project.

GitHub Actions was disabled on this fork at the [December 28 verification](UPSTREAM_REVIEW.md#verification-on-december-28-2026). Run the checks below locally unless you can confirm a workflow run for your commit.

```sh
docker build --pull -t local/transmission:test .
docker build --pull -t local/proxy:test proxy
docker build --pull -t local/rss:test plugins/rss
python3 -m unittest discover -s tests -v
bash tests/smoke.sh
bash tests/smoke.sh local/transmission:test pull
bash tests/sidecars.sh
```

The unit tests need Python 3.9 or newer, Bash 4 or newer, Git, jq and unzip. The Docker tests use temporary certificates and an isolated, dual-stack network with no internet access. They compare VPN and direct TCP/UDP routes, test an existing UDP session during route loss, and check DNS isolation, authenticated RPC, tunnel recovery, watchdog restart and shutdown. The sidecar tests validate Nginx configuration and submit a matching RSS item to a local test RPC endpoint.

On macOS the system Bash is too old for the complete test suite. You can run it inside the built image.

```sh
git ls-files -z openvpn transmission scripts privoxy tests | \
  COPYFILE_DISABLE=1 tar --no-xattrs -cf - --null -T - | \
  docker run --rm -i --network none -u 911 local/transmission:test \
  bash -ec 'cd /tmp && tar xf - && python3 -m unittest discover -s tests -v'
```

With Actions enabled, image publishing from a fork requires the `DOCKERHUB_NAMESPACE` repository variable and the `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` secrets. Pull requests run verification only.

## Build the documentation

Run these commands in a Python virtual environment from the repository root.

```sh
python3 -m pip install --upgrade 'mkdocs<2' mkdocs-material
mkdocs build --strict
mkdocs serve
```

The documentation workflow checks the build and internal anchors. The generated `site/` directory stays local.

## Upstream

This fork builds on [haugene/docker-transmission-openvpn](https://github.com/haugene/docker-transmission-openvpn). Provider profiles are maintained separately in [vpn-configs-contrib](https://github.com/haugene/vpn-configs-contrib). Check the [upstream review](UPSTREAM_REVIEW.md) for the release baseline and changes carried in this fork.

To support the original maintainers, see [Patreon](https://www.patreon.com/haugene) or [PayPal](https://www.paypal.com/cgi-bin/webscr?cmd=_s-xclick&hosted_button_id=73XHRSK65KQYC).
