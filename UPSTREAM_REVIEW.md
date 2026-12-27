# Fork and upstream review

Verified 27 December 2026 at 05:43 UTC using Git over SSH and GitHub pull request metadata.

**Release recommendation** — Use [v5.5.2](https://github.com/haugene/docker-transmission-openvpn/releases/tag/v5.5.2) as the stable reference. Keep the two subsequent [dev changes](https://github.com/haugene/docker-transmission-openvpn/compare/v5.5.2...dev) for DNS compatibility and Transmission 4.1.5. Both changes are incorporated in this fork. No additional open PR needs to be merged wholesale.

**Revoke the exposed CyberGhost client key** with the provider and [mount a fresh profile](docs/provider-specific.md#cyberghost). Deleting the profile from the working tree and excluding it from Docker builds leaves the key in the published Git history. This review did not revoke credentials or rewrite history.

## Comparison before the fork update

GitHub confirms [alexeynesteruk/docker-transmission-openvpn](https://github.com/alexeynesteruk/docker-transmission-openvpn) is a fork of [haugene/docker-transmission-openvpn](https://github.com/haugene/docker-transmission-openvpn). Both default to `master`. Neither default branch nor `upstream/dev` advanced since the previous review. The common ancestor is `51e5f1bcb` from 3 December 2022.

| Reference | Tip | Commits unique to this reference vs. local HEAD | Commits unique to local HEAD |
| --- | --- | ---: | ---: |
| Local `master` and `origin/master` | `dbda035f7` | 0 | 0 |
| `upstream/master`, also the latest release `v5.5.2` | `1bf10174f` | 215 | 2 |
| `upstream/dev` | `c5c205e1e` | 217 | 2 |

The only fork-specific commits, `003dacf7c` and `dbda035f7`, created and updated the CyberGhost profile. These counts describe the starting point before the implementation and documentation commits. This fork applies selected upstream fixes directly. The upstream branches have not been merged. Use a local build from the updated fork to run its firewall and regression tests.

## Changes worth retaining

- **Stable release.** Keep the updated IPVanish endpoint and download checks (#3026, #3035), local PIA ZIP support (#2949), external OVPN configuration (#3034), corrected Flood download (#2997), restored Transmission Web Control (#3011) and file descriptor adjustment for the daemon (#3029).
- **[Dev #3007](https://github.com/haugene/docker-transmission-openvpn/pull/3007), `8ce9e4e3e`.** Remove incompatible `update-resolv-conf` hooks. The fork also disables OpenVPN 2.7's separate DNS helper and preserves the peer DNS switches.
- **[Dev #3053](https://github.com/haugene/docker-transmission-openvpn/pull/3053), `c5c205e1e`.** Use `haugene/transmission-base:4.1.5-ubuntu26.04`. The release used Transmission 4.1.3.
- **Remaining differences.** Upstream's Transmissionic UI, numeric `CONFIG_MOD_VERBOSITY`, `TRANSMISSION_LOG_LEVEL` and `OPEN_FILES_LIMIT` overrides are outside this patch. The fork’s clone fetcher requires a successful fresh fetch. Upstream's cached clone fallback (#3010) needs a way to verify the expected repository and revision before reuse.

## Pull requests

The fork has **zero PRs**. The parent has **718** total, including 541 merged, 164 closed without merge and **13 open**. All 718 records were counted and each open patch was compared with its declared base. Eight target `master` and five target `dev`. GitHub reported a conflict only for #2996. These mergeability checks apply to the parent branches. Decisions below describe this fork.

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
