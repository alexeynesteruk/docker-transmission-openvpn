#!/bin/bash

# Always attempt both shutdowns, even if the environment or one hook failed.
# shellcheck source=/dev/null
. /etc/transmission/environment-variables.sh
# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh

result=0
/etc/transmission/stop.sh || result=$?
if [[ -x /opt/privoxy/stop.sh ]]; then
  /opt/privoxy/stop.sh || result=$?
fi

# Restore DNS only after stopping clients, using this interface's own backup.
if [[ -n ${dev:-} ]]; then
  backup="/etc/resolv.conf-$dev.sv"
  if [[ -f $backup ]]; then
    cp "$backup" /etc/resolv.conf && rm -f "$backup" || result=$?
  elif [[ -x /sbin/resolvconf && ${PEER_DNS,,} == true && ${OVERRIDE_DNS_ACTIVE,,} != true ]]; then
    /sbin/resolvconf -d "$dev" || result=$?
  fi
fi
exit "$result"
