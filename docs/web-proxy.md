# Privoxy web proxy

Privoxy is optional and disabled by default. When enabled it runs inside the VPN container. The [kill switch](config-options.md#vpn-kill-switch) restricts its outgoing connections and DNS requests to the tunnel.

## Enable the proxy for local clients

Merge these settings into the existing `transmission` service in your [private Compose file](run-container.md#configure-compose). Keep its other environment settings and published ports.

```yaml
environment:
  WEBPROXY_ENABLED: "true"
  WEBPROXY_PORT: "8118"
ports:
  - "127.0.0.1:9091:9091"
  - "127.0.0.1:8118:8118"
```

Recreate the service and check its health. Configure the client on the Docker host to use `127.0.0.1` on port `8118` as its HTTP proxy. Privoxy has no built-in client authentication in this image. Keep port publishing limited to trusted clients.

| Variable | Behavior |
| --- | --- |
| `WEBPROXY_ENABLED` | Set to `true` to start Privoxy after Transmission. |
| `WEBPROXY_PORT` | Defaults to `8118`. Choose a port from 1024 through 65535 and update the container side of the port mapping. |
| `WEBPROXY_BIND_ADDRESS` | Defaults to the IPv4 address of `eth0` inside the container. `0.0.0.0` listens on every IPv4 interface in the container. |

The bind address controls where Privoxy listens inside the container. The left side of the Docker port mapping controls where the host accepts connections. The main health check also requires the Privoxy process when enabled.
