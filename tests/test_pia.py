"""Offline PIA API fixtures. Never access a provider or real credentials."""
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

UPDATER = Path(__file__).resolve().parents[1] / "openvpn/pia/update-port.sh"


class PortForwarding(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("jq", "base64", "cat"):
            (self.root / name).symlink_to(shutil.which(name))
        self.env = dict(PATH=str(self.root), dev='tun3', route_vpn_gateway='10.1.2.1',
                        common_name='test-server', TRANSMISSION_HOME=str(self.root),
                        RPC_RESPONSE='{"result":{"peer_port":51413}}',
                        DEBUG='true', ENABLE_UFW='true', STAGE='ok')
        (self.root / 'openvpn-credentials.txt').write_text('account\nquote"and\\slash\n')
        (self.root / 'transmission-credentials.txt').write_text('rpc\nTrue $secret with spaces\n')
        (self.root / 'settings.json').write_text(json.dumps({
            'rpc_url': '/custom/', 'rpc_port': 9191, 'rpc_authentication_required': True,
        }))
        self.env['PAYLOAD'] = base64.b64encode(
            b'{"port":45678,"expires_at":"2030-01-01T00:00:00Z"}').decode()
        self.stub("date", 'if [[ $1 == -d ]]; then echo 2000000000; else echo 1800000000; fi')
        self.stub("sleep", 'exit 77')  # Stop after the first successful binding.
        self.stub("ufw", 'echo "$*" >> firewall')
        self.stub("transmission-remote", """
            [[ $1 == http://localhost:9191/custom && $2 == -ne ]] || exit 4
            [[ $TR_AUTH == 'rpc:True $secret with spaces' ]] || exit 5
            echo "$*" >> rpc
            echo "$RPC_RESPONSE"
        """)
        self.stub("curl", """
            echo "$*" >> requests
            case "${!#}" in
              https://www.privateinternetaccess.com/api/client/v2/token)
                cat > login
                [[ $STAGE != token ]] || { echo '{}'; exit 0; }
                echo '{"token":"secret-token"}' ;;
              https://test-server:19999/getSignature)
                [[ $(cat) == secret-token ]] || exit 3
                [[ $STAGE != signature ]] || { echo '{"status":"ERROR"}'; exit 0; }
                echo '{"status":"OK","signature":"sensitive","payload":"'"$PAYLOAD"'"}' ;;
              https://test-server:19999/bindPort)
                [[ $(cat <&3) == "$PAYLOAD" && $(cat <&4) == sensitive ]] || exit 6
                if [[ $STAGE == renewal && -f renew && ! -f retried ]]; then
                    : > retried
                    exit 35
                fi
                [[ $STAGE != outage ]] || exit 35
                [[ $STAGE != cert ]] || exit 60
                [[ $STAGE != bind ]] || { echo '{"status":"ERROR"}'; exit 0; }
                echo '{"status":"OK"}' ;;
              *) exit 2 ;;
            esac
        """)

    def stub(self, name, code):
        path = self.root / name
        path.write_text('#!/bin/bash\n' + code)
        path.chmod(0o755)

    def run_updater(self, **changes):
        script = UPDATER.read_text().replace('/config/', str(self.root) + '/')
        result = subprocess.run([shutil.which('bash'), '-xc', script], cwd=self.root,
                                env={**self.env, **changes}, capture_output=True, text=True, timeout=5)
        for secret in ('secret-token', 'quote"', 'sensitive', 'True $secret'):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return result

    def test_token_binding_and_authenticated_rpc(self):
        result = self.run_updater()
        self.assertEqual(result.returncode, 77, result.stdout + result.stderr)
        self.assertEqual(json.loads((self.root / 'login').read_text()),
                         {'username': 'account', 'password': 'quote"and\\slash'})
        args = (self.root / 'requests').read_text()
        self.assertIn('--connect-to test-server:19999:10.1.2.1:19999', args)
        self.assertIn('--cacert /etc/openvpn/pia-ca.crt', args)
        self.assertNotIn('--insecure', args)
        self.assertNotIn('secret-token', args)
        self.assertIn('-p 45678', (self.root / 'rpc').read_text())
        self.assertEqual((self.root / 'firewall').read_text(), 'deny 51413\nallow 45678\n')

    def test_legacy_rpc_success_has_string_result(self):
        result = self.run_updater(ENABLE_UFW='True',
                                  RPC_RESPONSE='{"result":"success","arguments":{"peer-port":51413}}')
        self.assertEqual(result.returncode, 77, result.stderr)
        self.assertIn('-p 45678', (self.root / 'rpc').read_text())
        self.assertEqual((self.root / 'firewall').read_text(), 'deny 51413\nallow 45678\n')

    def test_existing_peer_port_still_needs_a_firewall_rule_after_recreation(self):
        result = self.run_updater(RPC_RESPONSE='{"result":{"peer_port":45678}}')
        self.assertEqual(result.returncode, 77, result.stderr)
        self.assertNotIn('-p 45678', (self.root / 'rpc').read_text())
        self.assertEqual((self.root / 'firewall').read_text(), 'allow 45678\n')

    def test_missing_reservation_expiry_never_reaches_bind(self):
        result = self.run_updater(PAYLOAD=base64.b64encode(b'{"port":45678}').decode())
        self.assertNotIn(result.returncode, (0, 77))
        self.assertNotIn('/bindPort', (self.root / 'requests').read_text())

    def test_bad_peer_port_is_retried_without_firewall_changes(self):
        self.stub('sleep', '[[ $1 == 5 ]] || exit 77')
        result = self.run_updater(RPC_RESPONSE='{"result":{"peer_port":-1}}')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual((self.root / 'rpc').read_text().count('-j -si'), 12)
        self.assertFalse((self.root / 'firewall').exists())

    def test_tls_eof_during_renewal_replays_binding_only(self):
        self.stub('sleep', """
            echo "$1" >> delays
            if [[ $1 == 900 ]]; then
                [[ ! -f renew ]] || exit 77
                : > renew
            fi
        """)
        result = self.run_updater(STAGE='renewal')
        self.assertEqual(result.returncode, 77, result.stderr)
        self.assertEqual((self.root / 'delays').read_text().splitlines(), ['900', '5', '900'])
        requests = (self.root / 'requests').read_text()
        self.assertEqual(requests.count('/bindPort'), 3)
        self.assertEqual(requests.count('/getSignature'), 1)
        self.assertEqual((self.root / 'rpc').read_text().count('-p 45678'), 1)

    def test_outage_has_bounded_backoff_and_no_port_change(self):
        self.stub('sleep', 'echo "$1" >> delays')
        result = self.run_updater(STAGE='outage')
        self.assertEqual(result.returncode, 1)
        self.assertEqual((self.root / 'delays').read_text().splitlines(), ['5', '10', '20', '40'])
        self.assertEqual((self.root / 'requests').read_text().count('/bindPort'), 5)
        self.assertFalse((self.root / 'rpc').exists())
        self.assertFalse((self.root / 'firewall').exists())

    def test_failures_never_change_ports(self):
        for options in [dict(STAGE='token'), dict(STAGE='signature'), dict(STAGE='bind'),
                        dict(STAGE='cert'), dict(PAYLOAD='bm90LWpzb24='), dict(common_name='')]:
            with self.subTest(options=options):
                self.assertNotIn(self.run_updater(**options).returncode, (0, 77))
                self.assertFalse((self.root / 'rpc').exists())
                self.assertFalse((self.root / 'firewall').exists())
