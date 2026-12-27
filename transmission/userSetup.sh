#!/bin/bash
# Sourced by start.sh after writing settings.json.
RUN_AS=abc
# Avoid recursively changing existing host files on upgrades from the old
# root default. Keep permission management for explicitly configured users.
if [[ -z $GLOBAL_APPLY_PERMISSIONS ]]; then
    GLOBAL_APPLY_PERMISSIONS=${PUID:+true}
fi
PUID=${PUID:-911}
PGID=${PGID:-911}

for identity in "$PUID" "$PGID"; do
    if [[ -n "$identity" ]] &&
        { [[ ! "$identity" =~ ^[0-9]{1,10}$ ]] || (( 10#$identity > 4294967294 )); }; then
        fatal_error "PUID and PGID must be numeric user and group IDs"
    fi
done

PUID=$((10#$PUID))
PGID=$((10#$PGID))
(( PUID != 0 )) || fatal_error "The VPN firewall requires a non-root Transmission user. Choose a nonzero PUID."

setup_transmission_user() {
    if [[ "$(id -u abc)" != "$PUID" ]]; then
        usermod -o -u "$PUID" abc
    fi
    if [[ "$(id -g abc)" != "$PGID" ]]; then
        groupmod -o -g "$PGID" abc
    fi

    if [[ "$LOG_TO_STDOUT" == true ]]; then
        chown abc:abc /dev/stdout
    fi

    # Only Transmission's own files belong to the daemon. In particular, do
    # not recursively change /config, which also stores OpenVPN credentials.
    find "$TRANSMISSION_HOME" ! -name '*-credentials.txt' -exec chown -h abc:abc {} +
    chmod u+rwx "$TRANSMISSION_HOME"
    # Use only administrator-provided paths or the known volume defaults.
    # An RPC user can change settings.json and must not control recursive chown.
    TRANSMISSION_DOWNLOAD_DIR=${TRANSMISSION_DOWNLOAD_DIR:-/data/completed}
    TRANSMISSION_INCOMPLETE_DIR=${TRANSMISSION_INCOMPLETE_DIR:-/data/incomplete}
    TRANSMISSION_WATCH_DIR=${TRANSMISSION_WATCH_DIR:-/data/watch}
    paths=("$TRANSMISSION_DOWNLOAD_DIR" "$TRANSMISSION_INCOMPLETE_DIR" "$TRANSMISSION_WATCH_DIR")

    if [[ "$GLOBAL_APPLY_PERMISSIONS" == true ]]; then
        echo "Setting owner for transmission paths to ${PUID}:${PGID}"
        mkdir -p -- "${paths[@]}"
        chown -R abc:abc -- "${paths[@]}"

        # Transmission 3 uses a decimal integer and 4 can serialize an octal string.
        mask=$(jq -er '.umask // 2 | if type == "string" then "0" + . else . end' "$TRANSMISSION_HOME/settings.json")
        if [[ ! "$mask" =~ ^(0[0-7]{1,4}|[1-9][0-9]{0,2}|0)$ ]] || (( mask > 0777 )); then
            fatal_error "Invalid Transmission umask"
        fi
        printf -v dir_perms '%03o' "$((0777 & ~mask))"
        printf -v file_perms '%03o' "$((0666 & ~mask))"
        echo "Download permissions for directories $dir_perms and files $file_perms"
        find "$TRANSMISSION_DOWNLOAD_DIR" "$TRANSMISSION_INCOMPLETE_DIR" -type d -exec chmod "$dir_perms" {} +
        find "$TRANSMISSION_DOWNLOAD_DIR" "$TRANSMISSION_INCOMPLETE_DIR" -type f -exec chmod "$file_perms" {} +
        chmod -R -- o=rX,ug=rwX "$TRANSMISSION_WATCH_DIR"
    else
        # Preserve existing volume permissions, but don't create root-owned
        # directories the unprivileged daemon cannot write to on first run.
        for directory in "${paths[@]}"; do
            if [[ ! -d "$directory" ]]; then
                mkdir -p -- "$directory"
                chown abc:abc -- "$directory"
            fi
        done
    fi
}
setup_transmission_user

echo "
-------------------------------------
Transmission will run as
-------------------------------------
User name:   ${RUN_AS}
User uid:    $(id -u "$RUN_AS")
User gid:    $(id -g "$RUN_AS")
-------------------------------------
"

export PUID PGID RUN_AS
