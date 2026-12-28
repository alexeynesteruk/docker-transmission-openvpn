#!/bin/bash

# shellcheck source=openvpn/utils.sh
source /etc/openvpn/utils.sh || exit 1
SELFHEAL_INTERVAL=${SELFHEAL_INTERVAL:-1m}
SELFHEAL_TIMEOUT=${SELFHEAL_TIMEOUT:-30s}
SELFHEAL_START_PERIOD=${SELFHEAL_START_PERIOD:-0s}
SELFHEAL_RETRIES=${SELFHEAL_RETRIES:-3}

# Convert to integer milliseconds so the startup deadline works for subsecond
# durations too. Reject malformed or zero polling periods before the loop.
duration_ms() {
    [[ "$1" =~ ^([0-9]+([.][0-9]+)?)(ms|s|m|h)$ ]] || return 1
    awk -v value="${BASH_REMATCH[1]}" -v unit="${BASH_REMATCH[3]}" 'BEGIN {
        scale = (unit == "ms" ? 1 : unit == "s" ? 1000 : unit == "m" ? 60000 : 3600000)
        printf "%.0f", value * scale
    }'
}

seconds() {
    printf '%d.%03d' "$(($1 / 1000))" "$(($1 % 1000))"
}

if ! interval_ms=$(duration_ms "$SELFHEAL_INTERVAL") || (( interval_ms <= 0 )); then
    fatal_error "Invalid SELFHEAL_INTERVAL"
fi
if ! timeout_ms=$(duration_ms "$SELFHEAL_TIMEOUT") || (( timeout_ms <= 0 )); then
    fatal_error "Invalid SELFHEAL_TIMEOUT"
fi
start_ms=$(duration_ms "$SELFHEAL_START_PERIOD") || fatal_error "Invalid SELFHEAL_START_PERIOD"
[[ "$SELFHEAL_RETRIES" =~ ^[1-9][0-9]*$ ]] || fatal_error "Invalid SELFHEAL_RETRIES"
if [[ ${1:-} == --check-config ]]; then
    exit 0
fi

interval=$(seconds "$interval_ms")
timeout_seconds=$(seconds "$timeout_ms")
start_period_end=$(( $(date +%s%3N) + start_ms ))
retries_remaining=$SELFHEAL_RETRIES
healthy=false
echo "SELFHEAL: Waiting for the container to become healthy..."
while sleep "$interval"; do
    # GNU timeout manages a process group, including the ping and DNS checks.
    if timeout --kill-after=5s "$timeout_seconds" /etc/scripts/healthcheck.sh >/dev/null; then
        if [[ "$healthy" == false ]]; then
            echo "SELFHEAL: Container is healthy."
        fi
        healthy=true
        retries_remaining=$SELFHEAL_RETRIES
    elif [[ "$healthy" == true ]] || (( $(date +%s%3N) >= start_period_end )); then
        (( retries_remaining -= 1 ))
        if (( retries_remaining == 0 )); then
            echo "SELFHEAL: Failed $SELFHEAL_RETRIES consecutive health checks, exiting..."
            kill 1
            exit 1
        fi
        echo "SELFHEAL: Health check failed, $retries_remaining retries remaining."
    fi
done
