# RSS plugin

The optional [transmission-rss](https://github.com/nning/transmission-rss) sidecar reads a feed and submits matching items to Transmission over RPC. It runs outside the VPN firewall. Its feed requests use the sidecar's own network.

## Configure the sidecar

Add this service under `services` alongside `transmission` in the [private Compose file](run-container.md#configure-compose). The two containers must share a Docker network.

```yaml
services:
  rss:
    build: ./plugins/rss
    image: local/rss:test
    depends_on:
      transmission:
        condition: service_healthy
    volumes:
      - /path/to/private/transmission-rss.conf:/etc/transmission-rss.conf:ro
```

Create the private configuration file on the host before starting the service. Keep it outside the repository, restrict its permissions and replace each placeholder. Use the same RPC username and password as Transmission. The download path is a path inside the Transmission container.

```yaml
feeds:
  - url: "https://example.invalid/feed"
    download_path: /data/completed
server:
  host: transmission
  port: 9091
  rpc_path: /transmission/rpc
login:
  username: "replace-with-rpc-username"
  password: "replace-with-rpc-password"
```

If you changed the RPC port or path, update the sidecar to match. With the project and Compose file selected, run `docker compose up -d --build rss`. Avoid debug logging because it can reveal credentials and signed feed URLs.

## Environment settings

A mounted `/etc/transmission-rss.conf` takes precedence over environment settings. Without it the plugin generates a private file in `/run` from `RSS_URL`, optional `RSS_REGEXP` and `TRANSMISSION_DOWNLOAD_DIR`.

The generated configuration contacts `transmission:9091` at `/transmission/rpc`. If the daemon uses a different port or base path, set the same `TRANSMISSION_RPC_PORT` and `TRANSMISSION_RPC_URL` on the RSS service. For example, `TRANSMISSION_RPC_URL=/custom/` sends requests to `/custom/rpc`.

For authenticated RPC, set `TRANSMISSION_RPC_AUTHENTICATION_REQUIRED=true`, `TRANSMISSION_RPC_USERNAME` and `TRANSMISSION_RPC_PASSWORD` on the RSS service. Environment variables can be visible through Docker inspection.
