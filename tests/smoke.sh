#!/usr/bin/env bash
# Test the actual OpenVPN route hooks, daemon and RPC over an isolated Docker network.
set -euo pipefail
image=${1:-local/transmission:test}
network="transmission-test-$$"
peer="vpn-peer-$$"
client="vpn-client-$$"
profile_volume="vpn-profile-$$"
cleanup() {
    if [[ $? != 0 ]]; then
        docker logs "$peer" 2>&1 | tail -25 || true
        docker logs "$client" 2>&1 | tail -60 || true
    fi
    docker rm -fv "$client" "$peer" >/dev/null 2>&1 || true
    docker volume rm "$profile_volume" >/dev/null 2>&1 || true
    docker network rm "$network" >/dev/null 2>&1 || true
}
docker network create --internal --ipv6 "$network" >/dev/null
trap cleanup EXIT

# Use a private test CA. The only copy of the client key outside the peer
# is streamed to the disposable client container.
docker run -d --network "$network" --cap-add NET_ADMIN --name "$peer" "$image" sleep 180 >/dev/null
docker exec -i "$peer" bash -e <<'PEER'
umask 077
mkdir -p /dev/net
[[ -c /dev/net/tun ]] || mknod /dev/net/tun c 10 200
cd /tmp
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -noenc -days 1 \
  -subj /CN=smoke-ca -keyout ca.key -out ca.crt
for name in server client; do
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -noenc \
    -subj "/CN=$name" -keyout "$name.key" -out "$name.csr"
  openssl x509 -req -in "$name.csr" -CA ca.crt -CAkey ca.key -days 1 -out "$name.crt"
done
cat >default.ovpn <<EOF
tls-client
dev tun
disable-dco
nobind
remote $(ip -o -4 addr show dev eth0 | awk '{split($4, a, "/"); print a[1]}') 1194
ifconfig 10.77.0.2 10.77.0.1
verify-x509-name server name
<ca>
$(cat ca.crt)
</ca>
<cert>
$(cat client.crt)
</cert>
<key>
$(cat client.key)
</key>
EOF
PEER

# Exercise both static peer profiles and the usual server-pushed settings.
peer_options=(--ifconfig 10.77.0.1 10.77.0.2)
client_options=(-e OPENVPN_PROVIDER=CUSTOM -e SELFHEAL=false -e TRANSMISSION_WEB_UI=transmissionic
  -e OPEN_FILES_LIMIT=4096 -e TRANSMISSION_LOG_LEVEL=INFO -e CONFIG_MOD_VERBOSITY=4)
daemon_uid=911
active_profile=/etc/openvpn/custom/default.ovpn
if [[ ${2:-static} == pull ]]; then
  # A generated, read-only profile exercises the CyberGhost mount path
  # with relative client credentials. Keep the static case fully inline.
  docker exec -i -w /tmp "$peer" bash -e <<'PROFILE'
sed -i 's/^tls-client$/client/; /^ifconfig /d; /^<cert>$/,$d' default.ovpn
printf 'cert client.crt\nkey client.key\n' >> default.ovpn
PROFILE
  docker volume create "$profile_volume" >/dev/null
  docker exec -w /tmp "$peer" tar cf - default.ovpn client.crt client.key | docker run --rm -i --network none \
    -v "$profile_volume:/profiles" "$image" tar xf - -C /profiles
  daemon_uid=1000
  client_options=(-e OPENVPN_PROVIDER=CYBERGHOST -e PUID=1000 -e PGID=1000
    -e WEBPROXY_ENABLED=true -e WEBPROXY_BIND_ADDRESS=0.0.0.0
    --restart always -e SELFHEAL_INTERVAL=3s -e SELFHEAL_START_PERIOD=60s
    -v "$profile_volume:/etc/openvpn/cyberghost:ro")
  active_profile=/run/openvpn/active.ovpn
  peer_options=(--mode server --topology subnet --ifconfig 10.77.0.1 255.255.255.0
    --ifconfig-pool 10.77.0.2 10.77.0.10 255.255.255.0 --push 'topology subnet'
    --push 'dhcp-option DNS 10.77.0.1')
fi
docker create --network "$network" --cap-add NET_ADMIN --name "$client" --add-host vpn-test.invalid:10.77.0.1 \
  "${client_options[@]}" -e OPENVPN_USERNAME=test -e OPENVPN_PASSWORD=test \
  -e HEALTH_CHECK_HOST=10.77.0.1 \
  -e TRANSMISSION_RPC_AUTHENTICATION_REQUIRED=true -e TRANSMISSION_RPC_USERNAME=smoke \
  -e 'TRANSMISSION_RPC_PASSWORD=True $literal test' -e TRANSMISSION_RPC_PORT=9191 \
  "$image" >/dev/null
if [[ ${2:-static} != pull ]]; then
  docker cp "$peer:/tmp/default.ovpn" - | docker cp - "$client:/etc/openvpn/custom/"
fi
docker start "$client" >/dev/null
for _ in {1..30}; do
  docker exec "$client" pidof openvpn >/dev/null && break
  sleep 1
done
docker exec "$client" pidof openvpn >/dev/null
sleep 2
if docker exec "$client" pidof transmission-daemon; then
  echo 'Transmission started before the VPN was connected' >&2
  exit 1
fi
docker exec -d -w /tmp "$peer" openvpn --tls-server --dev tun --disable-dco \
  "${peer_options[@]}" --ca ca.crt --cert server.crt --key server.key \
  --dh none --log /tmp/peer.log
for _ in {1..30}; do
  docker exec "$client" grep -qs '^; status success' "$active_profile" && break
  sleep 1
done
docker exec "$client" grep -qs '^; status success' "$active_profile" || {
  docker exec "$peer" cat /tmp/peer.log
  exit 1
}
if [[ ${2:-static} == pull ]]; then
  docker exec "$client" grep -Fx 'nameserver 10.77.0.1' /etc/resolv.conf
  docker exec "$client" grep -Fx 'key /etc/openvpn/cyberghost/client.key' "$active_profile"
  docker exec "$client" grep -Fx 'key client.key' /etc/openvpn/cyberghost/default.ovpn
else
  docker exec "$client" grep -Fx 'verb 4' "$active_profile"
  docker exec "$client" bash -ec '
    pid=$(pidof transmission-daemon)
    grep -Eq "^Max open files +4096 " "/proc/$pid/limits"
    grep -azFxq -- "--log-level=info" "/proc/$pid/cmdline"
    test -s /opt/transmission-ui/transmissionic/index.html
  '
fi
docker exec -e HEALTH_CHECK_HOST=vpn-test.invalid "$client" /etc/scripts/healthcheck.sh
docker exec "$client" bash -ec '
  test "$(stat -c %a /config/openvpn-credentials.txt)" = 600
  test "$(stat -c %a /config/transmission-credentials.txt)" = 600
  status=/proc/$(pidof transmission-daemon)/status
  test "$(ps -o uid= -p "$(pidof transmission-daemon)" | xargs)" = "${PUID:-911}"
  grep -Eq "^CapEff:[[:space:]]+0+$" "$status"
  grep -Eq "^NoNewPrivs:[[:space:]]+1$" "$status"
  ss -H -ltn | grep -F "10.77.0.2:51413"
  if transmission-remote 9191 -si >/dev/null 2>&1; then exit 1; fi
  TR_AUTH="$TRANSMISSION_RPC_USERNAME:$TRANSMISSION_RPC_PASSWORD" transmission-remote 9191 -ne -si >/dev/null
'

# The same destination is reachable over the tunnel and via plain Ethernet.
# Exercise real sockets with the daemon's UID. Root is the positive control
# for the fallback route, so missing connectivity cannot make this test pass.
peer_v4=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$peer")
peer_v6=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.GlobalIPv6Address}}{{end}}' "$peer")
client_v4=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$client")
target=198.51.100.42
docker exec "$peer" ip addr add "$target/32" dev lo
for container in "$client" "$peer"; do
    docker cp "$(dirname "$0")/egress.py" "$container:/tmp/egress.py"
done
docker exec -d "$peer" python3 /tmp/egress.py serve "$target"
wait_for_file() {
    docker exec "$1" timeout 8 bash -c 'until [[ -f "$1" ]]; do sleep 0.05; done' -- "$2"
}
wait_for_file "$peer" /tmp/echo-ready
probe() {
    docker exec -u "$1" "$client" python3 /tmp/egress.py "$2" "$3"
}
docker exec "$client" ip route replace "$target/32" dev tun0
probe "$daemon_uid" allowed "$target"
if [[ ${2:-static} == pull ]]; then probe privoxy allowed "$target"; fi
probe 0 allowed "$peer_v4"
probe "$daemon_uid" blocked "$peer_v4"
probe 0 allowed "$peer_v6"
probe "$daemon_uid" blocked "$peer_v6"
# Docker's DNS stub can forward requests outside the tunnel via the host.
docker exec "$client" nslookup -timeout=1 -retry=1 -type=A "$peer" 127.0.0.11 >/dev/null
if docker exec -u "$daemon_uid" "$client" nslookup -timeout=1 -retry=1 -type=A "$peer" 127.0.0.11 >/dev/null; then
  echo 'Transmission could query the Docker DNS stub' >&2
  exit 1
fi

# Route loss alone must block egress even while OpenVPN is still running.
docker exec -d -u "$daemon_uid" "$client" python3 /tmp/egress.py established "$target"
wait_for_file "$client" /tmp/session-ready
docker exec "$client" ip route replace "$target/32" via "$peer_v4" dev eth0
docker exec "$client" touch /tmp/route-changed
wait_for_file "$client" /tmp/session-done
probe 0 allowed "$target"
probe "$daemon_uid" blocked "$target"
if [[ ${2:-static} == pull ]]; then probe privoxy blocked "$target"; fi
docker exec "$client" ip link set tun0 down
probe 0 allowed "$target"
probe "$daemon_uid" blocked "$target"
probe "$daemon_uid" blocked "$peer_v6"
docker exec "$peer" test ! -e /tmp/egress-leaked
docker exec -e 'TR_AUTH=smoke:True $literal test' "$peer" transmission-remote "$client_v4:9191" -ne -si >/dev/null
if docker exec "$client" /etc/scripts/healthcheck.sh >/dev/null 2>&1; then
  echo 'Disconnected VPN was reported healthy' >&2
  exit 1
fi
docker exec "$client" ip link set tun0 up
docker exec "$client" ip route replace "$target/32" dev tun0
probe "$daemon_uid" allowed "$target"
docker exec "$client" /etc/scripts/healthcheck.sh
if [[ ${2:-static} == pull ]]; then
  # Leave the link down through a real watchdog shutdown. Verify that the
  # restarted container reestablishes enforcement before resuming transfers.
  docker logs "$client" 2>&1 | grep -F 'SELFHEAL: Container is healthy.'
  docker exec "$client" ip link set tun0 down
  for _ in {1..60}; do
    if [[ $(docker inspect -f '{{.RestartCount}}' "$client") == 1 ]] &&
        docker exec "$client" /etc/scripts/healthcheck.sh >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  docker logs "$client" 2>&1 | grep -F 'SELFHEAL: Failed 3 consecutive health checks'
  test "$(docker inspect -f '{{.RestartCount}}' "$client")" = 1
  docker exec "$client" /etc/scripts/healthcheck.sh
  probe "$daemon_uid" allowed 10.77.0.1
  probe "$daemon_uid" blocked "$peer_v4"
  probe "$daemon_uid" blocked "$peer_v6"
  docker exec "$peer" test ! -e /tmp/egress-leaked
fi
docker stop --timeout 30 "$client" >/dev/null
docker logs "$client" 2>&1 | grep -F 'Stopping transmission-daemon'
if docker logs "$client" 2>&1 | grep -F "Device or resource busy"; then exit 1; fi
echo 'OpenVPN and Transmission smoke test passed'
