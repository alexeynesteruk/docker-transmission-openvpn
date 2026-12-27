#!/bin/bash

DEBUG=${DEBUG:-false}
if [[ $DEBUG != false ]]; then
  set -x
fi

log() {
  printf '%s\n' "$*" >&2
}

fatal_error() {
  printf '\e[41mERROR:\033[0m %s\n' "$*" >&2
  exit 1
}

# Match an address on an up tunnel, without accepting a wildcard bind.
tunnel_has_address() {
  [[ -n "$1" && -n "$2" && "$2" != 0.0.0.0 ]] &&
    ip -o -4 addr show dev "$1" up | awk -v addr="$2" '
      $3 == "inet" { split($4, ip, "/"); if (ip[1] == addr) found = 1 }
      END { exit !found }'
}
