import argparse
import os
import re
import shlex

parser = argparse.ArgumentParser(
    description='Store env vars into runnable .sh file with export statements',
)
parser.add_argument(
    'env_var_script_file',
    type=str,
    help='Path to variables-script.sh',
)

args = parser.parse_args()

wanted_variables = {
    'OPENVPN_PROVIDER',
    'DEBUG',
    'ENABLE_UFW',
    'PUID',
    'PGID',
    'DROP_DEFAULT_ROUTE',
    'GLOBAL_APPLY_PERMISSIONS',
    'LOG_TO_STDOUT',
    'OPEN_FILES_LIMIT',
    'DISABLE_PORT_UPDATER',
    'TZ',
    'PEER_DNS',
    'PEER_DNS_PIN_ROUTES',
    'OVERRIDE_DNS_ACTIVE',
    'MODIFY_CHOSEN_CONFIG',
    'CONFIG_MOD_FAILURE_SCRIPT',
    'CONFIG'
}

# The file is sourced as root and may contain credentials. Protect both
# newly created files and files from an earlier container start.
fd = os.open(args.env_var_script_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, 'w', encoding='utf-8', errors='surrogateescape') as script_file:
    os.fchmod(fd, 0o600)
    script_file.write('case $- in *x*) set +x; _restore_xtrace=1;; *) _restore_xtrace=0;; esac\n')
    for name, value in os.environ.items():
        if name not in wanted_variables and not name.startswith(('TRANSMISSION_', 'TR_', 'WEBPROXY_')):
            continue
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
            script_file.write(f'export {name}={shlex.quote(value)}\n')
    script_file.write('if [ "$_restore_xtrace" = 1 ]; then set -x; fi\nunset _restore_xtrace\n')
