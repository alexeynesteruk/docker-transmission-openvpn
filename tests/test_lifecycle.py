"""Exercise the real shell hooks with a temporary container tree and fake services."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.root = Path(space.name)
        self.home = self.root / 'config' / 'True home $(echo broken)'
        self.state = self.root / 'run/transmission-vpn'
        self.calls = self.root / 'calls'
        self.calls.touch()
        for directory in ('etc/transmission', 'etc/openvpn', 'etc/privoxy', 'bin', 'run', 'usr/sbin', 'usr/bin'):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        for name in ('awk', 'bash', 'cat', 'chmod', 'find', 'jq', 'mkdir', 'python3', 'rm', 'tr'):
            (self.root / 'bin' / name).symlink_to(shutil.which(name))
        for file in ('transmission/updateSettings.py', 'transmission/default-settings.json',
                     'transmission/firewall.sh', 'openvpn/utils.sh'):
            shutil.copy(ROOT / file, self.root / 'etc' / file)
        (self.root / 'etc/transmission/userSetup.sh').write_text(self.script('transmission/userSetup.sh'))
        self.env_file = self.root / 'etc/transmission/environment-variables.sh'
        self.env_file.write_text("export TRANSMISSION_RPC_PASSWORD='a True TRANSMISSION_BIND_ADDRESS_IPV4 example'\n")

        # No PATH fallback to real network, account, or service commands.
        self.stub('chown', 'echo "chown $*" >> calls')
        self.stub('id', 'echo 911')
        self.stub('ip', '''if [[ $1 == -j ]]; then
    echo '[{"ifindex":7,"linkinfo":{"info_kind":"tun"}}]'
else
    echo "2: tun1 inet 10.9.0.5 peer 10.9.0.1/32 scope global"
fi''')
        self.policy = self.root / 'active-policy'
        self.policy.write_text('''{"nftables":[
            {"chain":{"name":"output","hook":"output"}},
            {"rule":{"chain":"output","expr":[{"match":{"op":"==","left":{"meta":{"key":"skuid"}},"right":911}},{"jump":{"target":"vpn_only"}}]}},
            {"rule":{"chain":"vpn_only","expr":[{"match":{"op":"==","left":{"meta":{"key":"oif"}},"right":"tun1"}},{"return":null}]}},
            {"rule":{"chain":"vpn_only","expr":[{"counter":{"packets":1,"bytes":32}},{"drop":null}]}}
        ]}''')
        self.stub('nft', '''if [[ $1 == -j ]]; then
    cat active-policy
else
    cat > rules
    echo nft >> calls
fi''')
        self.stub('setpriv', 'echo "setpriv ${*:1:5}" >> calls\nshift 5\nexec "$@"')
        self.stub('usr/bin/transmission-daemon', 'printf "%s\\n" "$@" >> calls')
        self.stub('sleep', 'echo "sleep $*" >> calls')

    def stub(self, name, body):
        file = self.root / (name if '/' in name else 'bin/' + name)
        file.write_text('#!/bin/bash\n' + body + '\n')
        file.chmod(0o755)

    def script(self, file):
        return re.sub(r'(?<![\w/])/(etc|run|data|config|scripts|usr|sbin)/',
                      lambda m: str(self.root) + m.group(), (ROOT / file).read_text())

    def run_hook(self, file, ok=True, **options):
        # Never issue a real signal, even during the self-heal timeout path.
        source = 'kill() { echo "kill $*" >> calls; }\n' + self.script(file)
        env = dict(PATH=str(self.root / 'bin'), dev='tun1', ifconfig_local='10.9.0.5',
                   TRANSMISSION_HOME=str(self.home), TRANSMISSION_DOWNLOAD_DIR='completed files',
                   TRANSMISSION_WATCH_DIR='watch', TRANSMISSION_INCOMPLETE_DIR='incomplete',
                   GLOBAL_APPLY_PERMISSIONS='true')
        env = {k: v for k, v in {**env, **options}.items() if v is not None}
        result = subprocess.run(['bash', '-c', source], cwd=self.root, env=env,
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        return result

    def test_new_nonroot_home_is_private_and_paths_stay_literal(self):
        result = self.run_hook('transmission/start.sh', PUID='911', PGID='911',
                               DEBUG='true', TRANSMISSION_UMASK='0027')
        settings = self.home / 'settings.json'
        values = json.loads(settings.read_text())
        self.assertEqual(values['bind-address-ipv4'], '10.9.0.5')
        self.assertEqual(values['bind-address-ipv6'], '::1')
        self.assertEqual(values['rpc-password'], 'a True TRANSMISSION_BIND_ADDRESS_IPV4 example')
        self.assertNotIn(values['rpc-password'], result.stderr + result.stdout)
        self.assertIn(values['rpc-password'], self.env_file.read_text())
        self.assertEqual(settings.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.root / 'completed files').stat().st_mode & 0o777, 0o750)
        self.assertIn('nft\nsetpriv --reuid=911 --regid=911 --groups=users --no-new-privs --bounding-set=-all\n'
                      f'-g\n{self.home}\n--logfile\n{self.home}/transmission.log\n', self.calls.read_text())
        rules = (self.root / 'rules').read_text()
        self.assertIn('table inet transmission_vpn', rules)
        self.assertIn('meta skuid 911 jump vpn_only', rules)
        self.assertIn('meta oif 7 return', rules)
        self.assertIn('ct direction reply ct state established tcp sport 9091', rules)
        self.assertIn('counter drop', rules)
        self.assertIn(f'chown -h abc:abc {self.home}', self.calls.read_text())
        self.assertEqual(self.state.read_text(), 'tun1 10.9.0.5 9091\n')

    def test_existing_settings_support_octal_strings_and_disabled_rpc(self):
        self.home.mkdir(parents=True)
        (self.home / 'settings.json').write_text('{"rpc_enabled": false, "umask": "077"}')
        self.run_hook('transmission/start.sh', PUID='911')
        self.assertEqual(self.state.read_text(), 'tun1 10.9.0.5 disabled\n')
        self.assertNotIn('tcp sport', (self.root / 'rules').read_text())
        self.assertEqual((self.root / 'completed files').stat().st_mode & 0o777, 0o700)

    def test_upstream_launch_options_remain_literal(self):
        self.stub('usr/bin/transmission-daemon',
                  'echo "$TRANSMISSION_WEB_HOME" >> calls\nprintf "%s\\n" "$@" >> calls')
        self.run_hook('transmission/start.sh', TRANSMISSION_WEB_UI='transmissionic',
                      TRANSMISSION_LOG_LEVEL='WARN')
        self.assertIn('/opt/transmission-ui/transmissionic\n', self.calls.read_text())
        self.assertIn('--log-level=warn\n', self.calls.read_text())
        self.calls.write_text('')
        result = self.run_hook('transmission/start.sh', OPEN_FILES_LIMIT='1; exit 2',
                               TRANSMISSION_LOG_LEVEL='debug --paused')
        self.assertIn('Ignoring invalid OPEN_FILES_LIMIT', result.stderr)
        self.assertNotIn('--paused', self.calls.read_text())

    def test_unset_directories_preserve_ui_settings_without_chowning_arbitrary_paths(self):
        self.home.mkdir(parents=True)
        settings = self.home / 'settings.json'
        settings.write_text('{"download-dir": "/untrusted", "rpc_port": 9191}')
        self.run_hook('transmission/start.sh', PUID='911', TRANSMISSION_DOWNLOAD_DIR=None,
                      TRANSMISSION_WATCH_DIR=None, TRANSMISSION_INCOMPLETE_DIR=None)
        self.assertEqual(json.loads(settings.read_text())['download-dir'], '/untrusted')
        self.assertEqual(self.state.read_text(), 'tun1 10.9.0.5 9191\n')
        self.assertNotIn('/untrusted', self.calls.read_text())
        for directory in ('completed', 'watch', 'incomplete'):
            self.assertIn(str(self.root / 'data' / directory), self.calls.read_text())

    def test_invalid_tunnel_identity_and_user_setup_fail_closed(self):
        for options in ({'ifconfig_local': ''}, {'ifconfig_local': '10.9.0.6'}, {'PUID': 'oops'},
                        {'PUID': '0'}, {'PUID': '000'}, {'PGID': '-1'}):
            self.run_hook('transmission/start.sh', ok=False, **options)
        self.assertFalse(self.state.exists())
        self.assertEqual(self.calls.read_text(), '')
        self.stub('setpriv', 'exit 1')
        self.run_hook('transmission/start.sh', ok=False)
        self.assertFalse(self.state.exists())

    def test_firewall_failure_or_ordinary_interface_blocks_launch(self):
        self.stub('nft', 'exit 1')
        result = self.run_hook('transmission/start.sh', ok=False)
        self.assertIn('Cannot install VPN firewall', result.stderr)
        self.stub('ip', '''if [[ $1 == -j ]]; then
    echo '[{"ifindex":2,"linkinfo":{"info_kind":"veth"}}]'
else
    echo "2: eth0 inet 10.9.0.5/24 scope global"
fi''')
        result = self.run_hook('transmission/start.sh', ok=False, dev='eth0')
        self.assertIn('Cannot identify the active OpenVPN interface', result.stderr)
        self.assertNotIn('setpriv', self.calls.read_text())
        self.assertFalse(self.state.exists())

    def test_default_uid_preserves_existing_downloads(self):
        (self.root / 'completed files').mkdir()
        self.run_hook('transmission/start.sh', GLOBAL_APPLY_PERMISSIONS='')
        self.assertIn('setpriv --reuid=911 --regid=911', self.calls.read_text())
        self.assertNotIn('completed files', self.calls.read_text())

    def test_untrusted_ports_never_enter_the_firewall(self):
        for port in ('0', '65536', '9191 return'):
            self.run_hook('transmission/start.sh', WEBPROXY_ENABLED='true', WEBPROXY_PORT=port, ok=False)
        self.assertFalse((self.root / 'rules').exists())
        self.assertNotIn('setpriv', self.calls.read_text())

    def test_healthcheck_distinguishes_unprotected_uid_and_blocked_dns(self):
        self.state.write_text('tun1 10.9.0.5 disabled\n')
        self.stub('pidof', 'echo 123')
        self.stub('ps', 'echo 0')
        self.assertIn('Unexpected Transmission user', self.run_hook('scripts/healthcheck.sh', ok=False).stderr)
        self.stub('ps', 'echo 911')
        self.stub('setpriv', 'exit 2')
        self.assertIn('DNS resolution failed', self.run_hook('scripts/healthcheck.sh', ok=False).stderr)

    def test_healthcheck_requires_hooked_firewall_and_unconditional_drop(self):
        self.state.write_text('tun1 10.9.0.5 disabled\n')
        self.stub('pidof', 'echo 123')
        self.stub('ps', 'echo 911')
        self.stub('ping', 'echo ping >> calls')
        policy = self.policy.read_text()
        for original, changed in [('"hook":"output"', '"hook":"input"'), ('"op":"=="', '"op":"!="'),
                                  ('"return":null', '"drop":null'), ('"counter"', '"match"')]:
            with self.subTest(changed=changed):
                self.policy.write_text(policy.replace(original, changed, 1))
                result = self.run_hook('scripts/healthcheck.sh', ok=False, HEALTH_CHECK_HOST='192.0.2.1')
                self.assertIn('firewall is missing', result.stderr)
        self.assertEqual(self.calls.read_text(), '')

    def test_healthcheck_requires_restricted_listening_proxy(self):
        self.state.write_text('tun1 10.9.0.5 disabled\n')
        self.stub('pidof', 'if [[ $1 == privoxy ]]; then echo 456; else echo 123; fi')
        self.stub('ps', 'if [[ $4 == 456 ]]; then echo "$PROXY_UID"; else echo 911; fi')
        self.stub('id', 'if [[ $2 == privoxy ]]; then echo 812; else echo 911; fi')
        self.stub('ping', 'echo ping >> calls')
        self.stub('ss', '[[ "$*" == *":8118" ]] && echo LISTEN')
        opts = dict(WEBPROXY_ENABLED='true', WEBPROXY_PORT='8118', HEALTH_CHECK_HOST='192.0.2.1')
        result = self.run_hook('scripts/healthcheck.sh', ok=False, PROXY_UID='0', **opts)
        self.assertIn('Unexpected Privoxy user', result.stderr)
        result = self.run_hook('scripts/healthcheck.sh', ok=False, PROXY_UID='812', **opts)
        self.assertIn('firewall is missing', result.stderr)
        policy = json.loads(self.policy.read_text())
        policy['nftables'].append({'rule': {'chain': 'output', 'expr': [
            {'match': {'op': '==', 'left': {'meta': {'key': 'skuid'}}, 'right': 812}},
            {'jump': {'target': 'vpn_only'}}]}})
        self.policy.write_text(json.dumps(policy))
        self.run_hook('scripts/healthcheck.sh', PROXY_UID='812', **opts)
        opts['WEBPROXY_PORT'] = '8119'
        result = self.run_hook('scripts/healthcheck.sh', ok=False, PROXY_UID='812', **opts)
        self.assertIn('Privoxy is not listening', result.stderr)
        self.assertEqual(self.calls.read_text(), 'ping\n')

    def test_disabled_permission_management_leaves_existing_data_alone(self):
        existing = self.root / 'completed files'
        existing.mkdir(mode=0o700)
        self.run_hook('transmission/start.sh', PUID='911', GLOBAL_APPLY_PERMISSIONS='false')
        self.assertNotIn('completed files', self.calls.read_text())
        self.assertEqual(existing.stat().st_mode & 0o777, 0o700)
        self.assertIn('chown abc:abc -- incomplete', self.calls.read_text())

    def test_stop_handles_multiple_processes_and_stale_pids(self):
        self.stub('pidof', 'if [[ -e once ]]; then echo 34; else : > once; echo "12 34"; fi')
        self.stub('ps', f'echo "/bin/bash {self.root}/etc/openvpn/pia/update-port.sh"')
        (self.root / 'run/transmission-port-updater.pid').write_text('98\n')
        self.run_hook('transmission/stop.sh', TRANSMISSION_TIMEOUT_SEC='0')
        self.assertEqual(self.calls.read_text().splitlines(),
                         ['kill -TERM -- -98', 'kill -TERM 12 34', 'kill -KILL 34'])
        self.calls.write_text('')
        self.stub('pidof', 'exit 1')
        self.run_hook('transmission/stop.sh')
        self.assertEqual(self.calls.read_text(), '')

    def test_healthcheck_requires_service_listener_and_active_tunnel(self):
        self.stub('pidof', '[[ "$1" == openvpn || "$1" == transmission-daemon ]] && echo 123')
        self.stub('ps', 'echo "  911"')
        self.stub('ss', '[[ "$*" == *":9191" ]] && echo LISTEN')
        self.stub('getent', 'echo "192.0.2.88 STREAM test"')
        self.stub('setpriv', 'echo "setpriv ${*:1:4}" >> calls\nshift 4\nexec "$@"')
        self.stub('ping', 'echo "ping $*" >> calls')
        self.state.write_text('tun1 10.9.0.5 9191\n')
        self.run_hook('scripts/healthcheck.sh', HEALTH_CHECK_HOST='192.0.2.2')
        self.assertEqual(self.calls.read_text(), 'ping -n -4 -I tun1 -c 2 -w 10 -- 192.0.2.2\n')
        self.run_hook('scripts/healthcheck.sh', WEBPROXY_ENABLED='true', ok=False)
        self.stub('ss', 'exit 0')
        self.run_hook('scripts/healthcheck.sh', ok=False)
        self.state.write_text('tun1 10.9.0.5 disabled\n')
        self.run_hook('scripts/healthcheck.sh')
        self.assertIn('setpriv --reuid=911 --regid=abc --clear-groups --no-new-privs\n'
                      'ping -n -4 -I tun1 -c 2 -w 10 -- 192.0.2.88', self.calls.read_text())
        self.stub('ping', 'exit 2')
        self.assertEqual(self.run_hook('scripts/healthcheck.sh', ok=False).returncode, 1)
        self.stub('ping', 'exit 0')
        self.stub('nft', """echo '{"nftables":[]}'""")
        self.assertIn('firewall is missing', self.run_hook('scripts/healthcheck.sh', ok=False).stderr)
        self.stub('ip', 'exit 1')
        self.run_hook('scripts/healthcheck.sh', ok=False)

    def test_selfheal_respects_start_period_timeout_and_consecutive_retries(self):
        self.stub('date', 'read -r t < clock; echo "$t"; echo "$((t+100))" > clock')
        self.stub('timeout', 'echo "timeout $2" >> calls; (( $(<clock) == 300 )) && [[ ! -e ok ]] && : > ok')
        (self.root / 'clock').write_text('0\n')
        self.run_hook('scripts/selfheal.sh', ok=False, SELFHEAL_START_PERIOD='200ms',
                      SELFHEAL_INTERVAL='0.1s', SELFHEAL_TIMEOUT='2s', SELFHEAL_RETRIES='2')
        # Failure in grace period, one failure, a success, then two failures.
        self.assertEqual(self.calls.read_text().splitlines(),
                         ['sleep 0.100', 'timeout 2.000'] * 5 + ['kill 1'])
        self.calls.write_text('')
        self.run_hook('scripts/selfheal.sh', ok=False, SELFHEAL_RETRIES='0')
        self.run_hook('scripts/selfheal.sh', ok=False, SELFHEAL_INTERVAL='bad')
        self.assertEqual(self.calls.read_text(), '')

    def test_proxy_rebinds_after_reconnect_without_wildcard_fallback(self):
        config = self.root / 'etc/privoxy/config'
        config.write_text('listen-address 127.0.0.1:8118\nlisten-address [::1]:8118\n')
        self.stub('usr/sbin/privoxy', 'echo started >> calls')
        self.stub('pidof', 'echo 22')
        for port in ('1023', '65536', 'abc'):
            self.run_hook('privoxy/scripts/start.sh', ok=False, WEBPROXY_ENABLED='true', WEBPROXY_PORT=port)
        self.stub('ip', 'exit 0')
        self.run_hook('privoxy/scripts/start.sh', ok=False, WEBPROXY_ENABLED='true', WEBPROXY_PORT='8118')
        self.assertEqual(self.calls.read_text(), '')
        self.run_hook('privoxy/scripts/start.sh', WEBPROXY_ENABLED='true', WEBPROXY_PORT='8118',
                      WEBPROXY_BIND_ADDRESS='0.0.0.0')
        self.assertEqual(config.with_name('config-vpn').read_text(), 'listen-address 0.0.0.0:8118\n')
        for address in ('172.17.0.2', '172.17.0.9'):
            self.stub('ip', f'echo "2: eth0 inet {address}/16 scope global"')
            self.run_hook('privoxy/scripts/start.sh', WEBPROXY_ENABLED='true', WEBPROXY_PORT='8118')
            self.assertEqual(config.with_name('config-vpn').read_text(), f'listen-address {address}:8118\n')
