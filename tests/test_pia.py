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
            echo '{"result":{"peer_port":51413}}'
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

    def test_failures_never_change_ports(self):
        for options in [dict(STAGE='token'), dict(STAGE='signature'), dict(STAGE='bind'),
                        dict(PAYLOAD='bm90LWpzb24='), dict(common_name='')]:
            with self.subTest(options=options):
                self.assertNotIn(self.run_updater(**options).returncode, (0, 77))
                self.assertFalse((self.root / 'rpc').exists())
                self.assertFalse((self.root / 'firewall').exists())
