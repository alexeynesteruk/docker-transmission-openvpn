### Web proxy configuration options

This container also contains a web-proxy server to allow you to tunnel your web-browser traffic through the same OpenVPN tunnel.
When enabled, Privoxy follows the same [VPN kill switch](config-options.md#vpn-kill-switch) as Transmission. It can reach only destinations and DNS servers routed through the VPN.
The proxy used is [Privoxy](https://www.privoxy.org/) and is highly configurable using the built in web interface avaialble on [config.privoxy.org](http://config.privoxy.org) (available once your browser is correctly configured to use the localhost:8118 HTTP Proxy).
This is useful if you are using a private tracker that needs to see you login from the same IP address you are torrenting from.
The default listening port is 8118. Note that only ports above 1024 can be specified as all ports below 1024 are privileged
and would otherwise require root permissions to run.
Remember to add a port binding for your selected (or default) port when starting the container.

| Variable           | Function                | Example                 |
| ------------------ | ----------------------- | ----------------------- |
| `WEBPROXY_ENABLED` | Enables the web proxy   | `WEBPROXY_ENABLED=true` |
| `WEBPROXY_PORT`    | Sets the listening port | `WEBPROXY_PORT=8118`    |
| `WEBPROXY_BIND_ADDRESS` | IPv4 address to listen on. Defaults to the address on eth0. | `WEBPROXY_BIND_ADDRESS=192.168.1.2` |

Use `0.0.0.0` only when you want the proxy listening on all IPv4 interfaces. Privoxy has no built-in client authentication here. Restrict access to trusted clients.
