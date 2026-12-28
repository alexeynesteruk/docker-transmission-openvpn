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
touch /run/transmission-rss.conf
chmod 644 /run/transmission-rss.conf
check_startup
ruby -ryaml -e '
  path = "/run/transmission-rss.conf"
  abort unless File.stat(path).mode & 0777 == 0600
  conf = YAML.load_file(path)
  abort unless conf["server"] == {"host"=>"transmission", "port"=>9091, "rpc_path"=>"/transmission/rpc"}
  feed = conf.fetch("feeds").first
  abort unless feed["url"] == ENV["RSS_URL"] && feed["regexp"] == ENV["RSS_REGEXP"]
  abort unless feed["download_path"] == ENV["TRANSMISSION_DOWNLOAD_DIR"]
  abort unless conf["login"]["password"] == ENV["TRANSMISSION_RPC_PASSWORD"]
'
mv /run/transmission-rss.conf /etc/transmission-rss.conf
unset RSS_URL
check_startup
test ! -f /run/transmission-rss.conf
rm /etc/transmission-rss.conf
export RSS_URL=http://127.0.0.1:1/rss
unset TRANSMISSION_RPC_USERNAME TRANSMISSION_RPC_PASSWORD
check_startup
ruby -ryaml -e 'abort if YAML.load_file("/run/transmission-rss.conf").key?("login")'
if TRANSMISSION_RPC_PORT=65536 timeout 5 ruby /etc/transmission-rss/start.rb > /tmp/log 2>&1; then exit 1; fi
grep -q 'Invalid TRANSMISSION_RPC_PORT' /tmp/log
if TRANSMISSION_RPC_URL=relative timeout 5 ruby /etc/transmission-rss/start.rb > /tmp/log 2>&1; then exit 1; fi
grep -q 'Invalid TRANSMISSION_RPC_URL' /tmp/log
RSS

# Deliver a local feed through the actual RSS client, without any external network.
docker run --rm -i --network none --add-host transmission:127.0.0.1 \
  -e RSS_URL=http://127.0.0.1:9191/feed -e RSS_REGEXP='^Match$' \
  -e TRANSMISSION_RPC_PORT=9191 -e TRANSMISSION_RPC_URL=/custom/ \
  -e TRANSMISSION_RPC_AUTHENTICATION_REQUIRED=YES -e TRANSMISSION_RPC_USERNAME=test \
  -e TRANSMISSION_RPC_PASSWORD=secret local/rss:test ruby - < "$(dirname "$0")/rss.rb"
