#!/bin/bash

# Missing startup metadata must not prevent shutdown.
# shellcheck source=/dev/null
. /etc/transmission/environment-variables.sh
# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh
rm -f /run/transmission-vpn

# Each tunnel has its own port reservation. Terminate the updater's process
# group, including any pending sleep or HTTP request, before routes disappear.
if [[ -f /run/transmission-port-updater.pid ]]; then
    read -r updater_pid < /run/transmission-port-updater.pid
    if [[ "$updater_pid" =~ ^[1-9][0-9]*$ ]] &&
        [[ "$(ps -p "$updater_pid" -o args=)" == *"/etc/openvpn/"*"/update-port.sh"* ]]; then
        kill -TERM -- "-$updater_pid"
    fi
    rm -f /run/transmission-port-updater.pid
fi

if [[ -x /scripts/transmission-pre-stop.sh ]]; then
    echo "Executing /scripts/transmission-pre-stop.sh"
    /scripts/transmission-pre-stop.sh "$@"
    echo "/scripts/transmission-pre-stop.sh returned $?"
fi

# pidof can return zero, one, or several space-separated PIDs. Always refresh
# before escalating, as a PID that exited may have been reassigned.
TRANSMISSION_TIMEOUT_SEC=${TRANSMISSION_TIMEOUT_SEC:-5}
[[ "$TRANSMISSION_TIMEOUT_SEC" =~ ^[0-9]+$ ]] || TRANSMISSION_TIMEOUT_SEC=5
read -r -a pids <<< "$(pidof transmission-daemon)"
if (( ${#pids[@]} )); then
    echo "Stopping transmission-daemon"
    kill -TERM "${pids[@]}"
    for ((i=0; i < 10#$TRANSMISSION_TIMEOUT_SEC; i++)); do
        pidof transmission-daemon >/dev/null || break
        sleep 1
    done
    read -r -a pids <<< "$(pidof transmission-daemon)"
    if (( ${#pids[@]} )); then
        echo "Sending SIGKILL to transmission-daemon"
        kill -KILL "${pids[@]}"
    fi
fi

if [[ -x /scripts/transmission-post-stop.sh ]]; then
    echo "Executing /scripts/transmission-post-stop.sh"
    /scripts/transmission-post-stop.sh "$@"
    echo "/scripts/transmission-post-stop.sh returned $?"
fi
