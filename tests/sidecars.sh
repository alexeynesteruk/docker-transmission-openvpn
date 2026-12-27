#!/usr/bin/env bash
set -euo pipefail

docker run --rm --network none --add-host transmission:127.0.0.1 local/proxy:test nginx -t
docker run --rm -i --network none -e 'RSS_URL=http://127.0.0.1:1/rss?test=1&token=feed-marker' \
  -e 'RSS_REGEXP=^Show[.]S\d+ #1$' -e 'TRANSMISSION_DOWNLOAD_DIR=/data/With: spaces' \
  -e TRANSMISSION_RPC_ENABLED=true -e TRANSMISSION_RPC_USERNAME=test \
  -e 'TRANSMISSION_RPC_PASSWORD=pass-marker # "True" $foo' local/rss:test sh -e <<'RSS'
check_startup() {
    ruby /etc/transmission-rss/start.rb > /tmp/log 2>&1 &
    pid=$!
    sleep 2
    kill -0 "$pid"
    grep -q 'transmission-rss 1.2.3' /tmp/log
    if grep -Eq 'feed-marker|pass-marker' /tmp/log; then exit 1; fi
    kill "$pid"
    wait "$pid" || true
}
check_startup
ruby -ryaml -e '
  path = "/run/transmission-rss.conf"
  abort unless File.stat(path).mode & 0777 == 0600
  conf = YAML.load_file(path)
  feed = conf.fetch("feeds").first
  abort unless feed["url"] == ENV["RSS_URL"] && feed["regexp"] == ENV["RSS_REGEXP"]
  abort unless feed["download_path"] == ENV["TRANSMISSION_DOWNLOAD_DIR"]
  abort unless conf["login"]["password"] == ENV["TRANSMISSION_RPC_PASSWORD"]
'
mv /run/transmission-rss.conf /etc/transmission-rss.conf
unset RSS_URL
check_startup
test ! -f /run/transmission-rss.conf
RSS
