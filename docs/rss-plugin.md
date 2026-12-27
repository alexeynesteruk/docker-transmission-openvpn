# RSS plugin

Build the sidecar with `docker build -t local/rss:test plugins/rss` from the repository root. It runs outside the Transmission firewall. Its feed requests use the sidecar’s own network.

The Transmission RSS plugin can optionally be run as a separate container. It allows downloading torrents based on an RSS URL, see [Plugin page](https://github.com/nning/transmission-rss).

```
$ docker run -d \
      -e "RSS_URL=<URL>" \
      --link <transmission-container>:transmission \
      --name "transmission-rss" \
      local/rss:test
```
The plugin generates a private configuration in `/run` at startup. Set `RSS_REGEXP` to filter entries and `TRANSMISSION_DOWNLOAD_DIR` to choose a directory. For RPC authentication, set `TRANSMISSION_RPC_AUTHENTICATION_REQUIRED=true`, `TRANSMISSION_RPC_USERNAME` and `TRANSMISSION_RPC_PASSWORD` on the RSS container.

Mount `/etc/transmission-rss.conf` for a custom configuration. A mounted file takes precedence over environment settings. Avoid debug logging because it includes login details and feed URLs.

```
$ docker run -d \
      -v <transmission-rss.conf>:/etc/transmission-rss.conf \
      --link <transmission-container>:transmission \
      --name "transmission-rss" \
      local/rss:test
```

transmission-rss.conf example

```
feeds:
  - url: <placeholder>
    download_path: <placeholder>
    regexp: <placeholder>
    
server:
  host: transmission
  port: 9091
  rpc_path: /transmission/rpc

login:
  username: <username>
  password: <password>

```