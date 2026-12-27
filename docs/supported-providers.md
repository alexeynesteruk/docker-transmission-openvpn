# Supported providers

The container chooses a profile source from `OPENVPN_PROVIDER`. The three internal integrations download profiles from the VPN provider. Other providers generally use [vpn-configs-contrib](https://github.com/haugene/vpn-configs-contrib). The external list is a reference, and actual profile availability can change. Check [provider settings](provider-specific.md) for endpoint selection.

If your provider generates private client certificates, use a [local profile](#local-profiles). CyberGhost has its own [mount path](provider-specific.md#cyberghost).

## Internal providers

| Provider Name             | Config Value (`OPENVPN_PROVIDER`) |
| :------------------------ | :-------------------------------- |
| IPVanish                  | `IPVANISH`                        |
| NordVPN                   | `NORDVPN`                         |
| Private Internet Access   | `PIA`                             |

## External providers

| Provider Name             | Config Value (`OPENVPN_PROVIDER`) |
| :------------------------ | :-------------------------------- |
| Anonine                   | `ANONINE`                         |
| AnonVPN                   | `ANONVPN`                         |
| BlackVPN                  | `BLACKVPN`                        |
| BTGuard                   | `BTGUARD`                         |
| Cryptostorm               | `CRYPTOSTORM`                     |
| ExpressVPN                | `EXPRESSVPN`                      |
| FastestVPN                | `FASTESTVPN`                      |
| FreeVPN                   | `FREEVPN`                         |
| FrootVPN                  | `FROOT`                           |
| FrostVPN                  | `FROSTVPN`                        |
| Getflix                   | `GETFLIX`                         |
| GhostPath                 | `GHOSTPATH`                       |
| Giganews                  | `GIGANEWS`                        |
| HideMe                    | `HIDEME`                          |
| HideMyAss                 | `HIDEMYASS`                       |
| IntegrityVPN              | `INTEGRITYVPN`                    |
| IronSocket                | `IRONSOCKET`                      |
| Ivacy                     | `IVACY`                           |
| IVPN                      | `IVPN`                            |
| OctaneVPN                 | `OCTANEVPN`                       |
| OVPN                      | `OVPN`                            |
| Privado                   | `PRIVADO`                         |
| PrivateVPN                | `PRIVATEVPN`                      |
| ProtonVPN                 | `PROTONVPN`                       |
| proXPN                    | `PROXPN`                          |
| PureVPN                   | `PUREVPN`                         |
| RA4W VPN                  | `RA4W`                            |
| SaferVPN                  | `SAFERVPN`                        |
| SlickVPN                  | `SLICKVPN`                        |
| SlickVPNCore              | `SLICKVPNCORE`                    |
| Smart DNS Proxy           | `SMARTDNSPROXY`                   |
| SmartVPN                  | `SMARTVPN`                        |
| Surfshark                 | `SURFSHARK`                       |
| TigerVPN                  | `TIGER`                           |
| TorGuard                  | `TORGUARD`                        |
| Trust.Zone                | `TRUSTZONE`                       |
| TunnelBear                | `TUNNELBEAR`                      |
| VPN.AC                    | `VPNAC`                           |
| VPNArea.com               | `VPNAREA`                         |
| VPNBook.com               | `VPNBOOK`                         |
| VPNFacile                 | `VPNFACILE`                       |
| VPN.ht                    | `VPNHT`                           |
| VPNTunnel                 | `VPNTUNNEL`                       |
| VPNUnlimited              | `VPNUNLIMITED`                    |
| VyprVPN                   | `VYPRVPN`                         |
| Windscribe                | `WINDSCRIBE`                      |
| ZoogVPN                   | `ZOOGVPN`                         |

## Local profiles

Keep credentials, keys and profiles outside this repository. Add the following settings to the `transmission` service in the [Compose example](run-container.md#configure-compose), retaining its existing `/data` and `/config` volumes and credentials.

```yaml
environment:
  OPENVPN_PROVIDER: CUSTOM
  OPENVPN_CONFIG: my-region
volumes:
  - /path/to/private/vpn:/etc/openvpn/custom:ro
```

The profile in this example is `my-region.ovpn`. Include any referenced certificate and key files in the mounted directory. When a profile is mounted read-only, startup modifies a temporary copy. Only use trusted profiles and setup scripts.

For a self-contained profile, mount a single file at `/etc/openvpn/custom/default.ovpn:ro` and omit `OPENVPN_CONFIG`. Keep `OPENVPN_PROVIDER=CUSTOM` and the VPN credentials. The container can load a new mounted profile without rebuilding the image.
