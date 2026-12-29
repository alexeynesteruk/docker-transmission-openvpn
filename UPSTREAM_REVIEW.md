# Fork and upstream review

Branch and pull request inventory taken on 27 December 2026. The merge and test results below were verified afterward.

## Synchronization status

The fork merged all 215 commits from [upstream master at v5.5.2](https://github.com/haugene/docker-transmission-openvpn/tree/1bf10174f81914e4d26687cdaf4af99cdb75746c). The merge keeps the fork's VPN firewall, restricted service accounts, watchdog, tests and local build instructions. The two later [dev changes](https://github.com/haugene/docker-transmission-openvpn/compare/v5.5.2...dev) for OpenVPN DNS compatibility and Transmission 4.1.5 are implemented locally. The separate `dev` branch has not been merged.

At [merge commit `c7f211400`](https://github.com/alexeynesteruk/docker-transmission-openvpn/commit/c7f211400f67352e777f20a58188b06052d60ead), GitHub reported **4 ahead, 0 behind** the parent. Later fork commits increase the first count. Use the [maintenance guide](docs/maintenance.md#compare-the-fork-with-upstream) to check the published branches today.

The [image verification run](https://github.com/alexeynesteruk/docker-transmission-openvpn/actions/runs/52067520637) passed 59 regression tests, both OpenVPN outage scenarios and the proxy and RSS checks. The [documentation build](https://github.com/alexeynesteruk/docker-transmission-openvpn/actions/runs/52067520597) passed as well. These checks used test profiles. They did not deploy a container or verify a live VPN account.

**Revoke the exposed CyberGhost client key** with the provider and [mount a fresh profile](docs/provider-specific.md#cyberghost). Deleting the profile from the working tree and excluding it from Docker builds leaves the key in the published Git history. This review did not revoke credentials or rewrite history.

## Verification on December 28, 2026

At [`4ad6a67be`](https://github.com/alexeynesteruk/docker-transmission-openvpn/commit/4ad6a67beddc68e74d36796f62b0c4cb446918d4), the fork was six commits ahead of `upstream/master` and zero behind. This update refreshed container packages, added bounded retries for PIA port binding and tightened provider, firewall, watchdog and RSS checks.

GitHub Actions was disabled on the fork. Local checks passed all 74 unit tests, both isolated OpenVPN outage scenarios, the Nginx and RSS integration tests and the strict documentation build. The [maintenance guide](docs/maintenance.md#verify-an-update) explains how to repeat these checks. Verify each deployment separately.

## History before the merge

The original common ancestor was `51e5f1bcb` from 3 December 2022. The fork added two CyberGhost profile commits and then the firewall and documentation update. The following counts are historical.

| Fork tip before the merge | Ahead of upstream master | Behind upstream master |
| --- | ---: | ---: |
| `dbda035f7` before the firewall changes | 2 | 215 |
| `1e0e30f84` with the firewall changes | 3 | 215 |

## Merge decisions

- **Stable release.** Keep the updated IPVanish endpoint and download checks (#3026, #3035), local PIA ZIP support (#2949), external OVPN configuration (#3034), corrected Flood download (#2997), restored Transmission Web Control (#3011) and file descriptor adjustment for the daemon (#3029).
- **[Dev #3007](https://github.com/haugene/docker-transmission-openvpn/pull/3007), `8ce9e4e3e`.** Remove incompatible `update-resolv-conf` hooks. The fork also disables OpenVPN 2.7's separate DNS helper and preserves the peer DNS switches.
- **[Dev #3053](https://github.com/haugene/docker-transmission-openvpn/pull/3053), `c5c205e1e`.** Use `haugene/transmission-base:4.1.5-ubuntu26.04`. The release used Transmission 4.1.3.
- **Upstream options.** The merge adds Transmissionic (#2589), numeric `CONFIG_MOD_VERBOSITY` and `TRANSMISSION_LOG_LEVEL` (#2564), and the `OPEN_FILES_LIMIT` override (#3029). The daemon runs as a non-root user with no Linux capabilities.
- **Offline profiles.** For `github_clone`, the fallback from #3010 uses a clean snapshot scoped to the repository, requested revision and provider. The default ZIP mode continues to require a fresh download.
- **Fork-specific choices.** The merge keeps the mandatory nftables policy, the newer base image, private volume layout, DNS and RPC protections, automated regression tests and documentation validation. The documentation workflow does not create a deployment branch.

## Pull requests

At review time the fork had **zero PRs**. The parent had **718** total, including 541 merged, 164 closed without merge and **13 open**. All 718 records were counted and each open patch was compared with its declared base. Eight target `master` and five target `dev`. GitHub reported a conflict only for #2996. These mergeability checks apply to the parent branches. Decisions below describe this fork.

| Open PR | Target and head | Disposition |
| --- | --- | --- |
| [#3047](https://github.com/haugene/docker-transmission-openvpn/pull/3047) Tracker lists | `dev` · `9402d6825` | **Defer.** Reloading remote lists on reconnect overwrites manual trackers and changes who receives torrent metadata. Keep as a separate opt-in proposal. |
| [#3044](https://github.com/haugene/docker-transmission-openvpn/pull/3044) PIA tokens | `master` · `f2f22ac53` | **Adapted.** Use the v2 token endpoint with JSON encoding, certificate verification and response validation. Live port forwarding requires an eligible PIA account. |
| [#3033](https://github.com/haugene/docker-transmission-openvpn/pull/3033) Privoxy bindings | `master` · `b4582282a` | **Covered.** An explicit wildcard is valid. Health checks report failure when Privoxy stops and leave healthy processes running. |
| [#3022](https://github.com/haugene/docker-transmission-openvpn/pull/3022) TrguiNG | `master` · `d6f1fa100` | **Defer.** Overlaps #2995. Both add v1.5.1 of the same optional interface. |
| [#3021](https://github.com/haugene/docker-transmission-openvpn/pull/3021) VyprVPN | `master` · `cb4da854e` | **Adapted.** Use external profiles, retain random selection if no default exists and recognize legacy names ending in `-128` or `-256`. |
| [#2996](https://github.com/haugene/docker-transmission-openvpn/pull/2996) Docker build warnings | `master` · `e52cc3860` | **Covered.** The Dockerfile uses `AS transmission-uis` and matching stage references. Skip the conflicting patch. |
| [#2995](https://github.com/haugene/docker-transmission-openvpn/pull/2995) TrguiNG | `dev` · `de81456d5` | **Defer.** If requested, evaluate one current TrguiNG release against Transmission 4.1 and the new UI build stage. |
| [#2984](https://github.com/haugene/docker-transmission-openvpn/pull/2984) Open files | `master` · `8e8b8970f` | **Superseded.** Preserve #3029's intent by raising the soft file limit to the runtime hard limit before `setpriv`. Avoid fixed limits for one user. |
| [#2982](https://github.com/haugene/docker-transmission-openvpn/pull/2982) Checkout | `master` · `9a26caa9c` | **Superseded.** Local workflows use `actions/checkout@v7`. |
| [#2978](https://github.com/haugene/docker-transmission-openvpn/pull/2978) IPv6 exposure | `dev` · `eb80c4450` | **Adapted.** The PR documents disabling IPv6. The fork installs IPv4 and IPv6 nftables rules before launch and binds IPv6 peers to the VPN address or loopback. Isolated TCP and UDP tests confirmed that direct IPv4 and IPv6 routes stayed blocked during tunnel loss and after a watchdog restart. |
| [#2970](https://github.com/haugene/docker-transmission-openvpn/pull/2970) Directory persistence | `dev` · `2c28a25b8` | **Adapted.** Preserve saved directories. Restrict recursive permission changes to administrator-selected paths and known defaults so RPC settings cannot redirect them. |
| [#2965](https://github.com/haugene/docker-transmission-openvpn/pull/2965) NordVPN errors | `dev` · `caf67fa66` | **Covered.** Fail on HTTP errors and validate the profile before replacing an existing file. |
| [#2964](https://github.com/haugene/docker-transmission-openvpn/pull/2964) Python setup | `master` · `44ef0cb42` | **Superseded.** The documentation workflow uses `actions/setup-python@v7`. |

Since the v5.5.2 release, the parent merged #3007 and #3053 into `dev` and closed [#3041](https://github.com/haugene/docker-transmission-openvpn/pull/3041) and [#3043](https://github.com/haugene/docker-transmission-openvpn/pull/3043) without merging. The fork’s entry point preserves an existing TUN character device. The closed proposals' additional device preflight and downstream branch policy are separate decisions.

## All remote branch tips

The fork advertises only `origin/master`. All 12 parent branches are listed below. Commit counts are relative to `upstream/master` and include merges. The generated site has independent history.

| Parent branch | Tip | Ahead / behind | Recommendation |
| --- | --- | ---: | --- |
| `master` | `1bf10174f` | 0 / 0 | Stable reference for tests and release comparisons. |
| `dev` | `c5c205e1e` | 2 / 0 | Retain the two fixes above. |
| `transmission-4.1.5` | `08377174c` | 2 / 0 | Skip. Its entire Git tree matches `dev` after #3053. |
| `haugene/fully-move-configs` | `0847f2f67` | 1 / 11 | Defer. It removes the bundled PIA, NordVPN and IPVanish implementations, making startup depend on downloaded provider scripts. |
| `copilot/fix-dns-requests-leak` | `a43a3eec6` | 4 / 23 | Covered by direct updates to Docker's resolver and restoration on tunnel shutdown. The related #3008 was closed. |
| `dependabot/github_actions/actions/checkout-6` | `9a26caa9c` | 1 / 34 | Superseded, same tip as #2982. |
| `dependabot/github_actions/actions/setup-python-6` | `44ef0cb42` | 1 / 34 | Superseded, same tip as #2964. |
| `script_security-remove` | `abd6b7427` | 2 / 146 | Skip. Removing `--script-security 2` can prevent the lifecycle hooks from running. Upstream reverted this change in #2708. |
| `pkishino-patch-1` | `f26d89030` | 7 / 180 | Skip the Ubuntu 20.04 build experiment. The current workflows build the main image and both sidecars. |
| `umak-2` | `d26b8322b` | 1 / 182 | Covered. The fork handles decimal numbers and octal strings. Upstream included the quote fix in #2632. |
| `forms` | `98af0e161` | 2 / 347 | Skip. The project already has a YAML issue form. |
| `gh-pages` | `b5da091c1` | Independent | Generated documentation for `1bf10174f`. Edit Markdown sources and rebuild the site. |
