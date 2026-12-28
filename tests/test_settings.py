"""Offline checks for startup settings and the shell environment used by VPN hooks."""

import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "transmission/default-settings.json"
UPDATE = ROOT / "transmission/updateSettings.py"
PERSIST = ROOT / "openvpn/persistEnvironment.py"


class StartupSettings(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = Path(directory.name) / "settings.json"
        self.script = Path(directory.name) / "environment-variables.sh"

    def update(self, **env):
        return subprocess.run(
            [sys.executable, UPDATE, DEFAULTS, self.settings],
            capture_output=True, text=True, env=env,
        )

    def test_existing_settings_keep_user_choices_and_get_missing_overrides(self):
        original = {"speed-limit-up": 250, "rpc-password": "{saved}", "extra": "custom"}
        self.settings.write_text(json.dumps(original))
        self.update(
            TRANSMISSION_BIND_ADDRESS_IPV4="10.8.0.1",
            TRANSMISSION_RPC_AUTHENTICATION_REQUIRED="TRUE",
            TRANSMISSION_RPC_PORT="9292",
            TRANSMISSION_RATIO_LIMIT="2.75",
        ).check_returncode()
        settings = json.loads(self.settings.read_text())
        self.assertEqual(settings["bind-address-ipv4"], "10.8.0.1")
        self.assertIs(settings["rpc-authentication-required"], True)
        self.assertEqual(settings["rpc-port"], 9292)
        self.assertEqual(settings["ratio-limit"], 2.75)
        for name, value in original.items():
            self.assertEqual(settings[name], value)

    def test_missing_tunnel_addresses_follow_underscore_settings(self):
        self.settings.write_text('{"rpc_enabled":false}')
        self.update(TRANSMISSION_BIND_ADDRESS_IPV4="10.8.0.1",
                    TRANSMISSION_BIND_ADDRESS_IPV6="::1").check_returncode()
        self.assertEqual(json.loads(self.settings.read_text()), {
            "rpc_enabled": False, "bind_address_ipv4": "10.8.0.1", "bind_address_ipv6": "::1",
            "download_dir": "/data/completed", "incomplete_dir": "/data/incomplete",
            "watch_dir": "/data/watch",
        })

    def test_defaults_for_missing_or_empty_settings(self):
        for contents in (None, ""):
            with self.subTest(contents=contents):
                if contents is not None:
                    self.settings.write_text(contents)
                self.update().check_returncode()
                settings = json.loads(self.settings.read_text())
                self.assertEqual(settings["rpc-port"], 9091)
                self.assertEqual(settings["download-dir"], "/data/completed")
                self.assertEqual(settings["incomplete-dir"], "/data/incomplete")
                self.assertEqual(settings["watch-dir"], "/data/watch")
                self.assertEqual(settings["rpc-password"], "")
                self.assertEqual(stat.S_IMODE(self.settings.stat().st_mode), 0o600)

    def test_directory_settings_persist_unless_explicitly_overridden(self):
        self.settings.write_text('{"download-dir":"/saved", "watch-dir":"/old"}')
        self.update(TRANSMISSION_WATCH_DIR="/data/True files").check_returncode()
        self.update().check_returncode()
        settings = json.loads(self.settings.read_text())
        self.assertEqual(settings["download-dir"], "/saved")
        self.assertEqual(settings["watch-dir"], "/data/True files")
        self.assertEqual(settings["incomplete-dir"], "/data/incomplete")

    def test_empty_directory_overrides_keep_saved_paths_and_defaults(self):
        self.settings.write_text('{"download_dir":"/saved"}')
        self.update(TRANSMISSION_DOWNLOAD_DIR="", TRANSMISSION_INCOMPLETE_DIR="",
                    TRANSMISSION_WATCH_DIR="").check_returncode()
        self.assertEqual(json.loads(self.settings.read_text()), {
            "download_dir": "/saved", "incomplete_dir": "/data/incomplete", "watch_dir": "/data/watch",
        })

    def test_corrupt_settings_fail_closed_and_stay_untouched(self):
        for contents in (b'{"rpc-password":"private"', b"null", b"[]", b"\xff", b" "):
            with self.subTest(contents=contents):
                self.settings.write_bytes(contents)
                result = self.update()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Repair it or move it aside", result.stderr)
                self.assertNotIn("private", result.stderr + result.stdout)
                self.assertEqual(self.settings.read_bytes(), contents)

    def test_invalid_overrides_do_not_corrupt_settings_or_disable_auth(self):
        original = '{"rpc-authentication-required": true, "rpc-password": "{saved}"}'
        for name, value in [
            ("TRANSMISSION_RPC_AUTHENTICATION_REQUIRED", "treu"),
            ("TRANSMISSION_RPC_PORT", "invalid"),
            ("TRANSMISSION_RPC_PORT", "0"),
            ("TRANSMISSION_RPC_PORT", "65536"),
            ("TRANSMISSION_RPC_PORT", "-1"),
            ("TRANSMISSION_RATIO_LIMIT", "NaN"),
            ("TRANSMISSION_UMASK", "0999"),
        ]:
            with self.subTest(setting=name, value=value):
                self.settings.write_text(original)
                result = self.update(**{name: value})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(name, result.stderr)
                self.assertEqual(self.settings.read_text(), original)

    def test_rpc_port_range_applies_to_underscore_settings(self):
        for port in (1, 65535):
            with self.subTest(port=port):
                self.settings.write_text('{"rpc_enabled":true}')
                self.update(TRANSMISSION_RPC_PORT=str(port)).check_returncode()
                original = self.settings.read_text()
                self.assertEqual(json.loads(original)["rpc_port"], port)
                result = self.update(TRANSMISSION_RPC_PORT="65536")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.settings.read_text(), original)

    def test_rpc_password_keeps_special_characters_and_stays_out_of_logs(self):
        password = "True $literal 'with spaces' & newline\n"
        for name in ("rpc-password", "rpc_password"):
            with self.subTest(name=name):
                self.settings.write_text(json.dumps({name: "old"}))
                result = self.update(TRANSMISSION_RPC_PASSWORD=password)
                result.check_returncode()
                self.assertNotIn(password, result.stdout + result.stderr)
                settings = json.loads(self.settings.read_text())
                self.assertEqual(settings[name], password)
                self.assertEqual(set(settings) & {"rpc-password", "rpc_password"}, {name})

    def test_legacy_decimal_and_octal_umask(self):
        for previous, override, expected in [
            (2, "18", 18), (2, "022", 18), (2, " 022 ", 18),
            ("002", "18", "022"), ("002", "077", "077"),
        ]:
            with self.subTest(previous=previous, override=override):
                self.settings.write_text(json.dumps({"umask": previous}))
                self.update(TRANSMISSION_UMASK=override).check_returncode()
                self.assertEqual(json.loads(self.settings.read_text())["umask"], expected)

    def test_hooks_receive_literal_values_without_tracing_secrets(self):
        env = {
            "TRANSMISSION_RPC_PASSWORD": "secret ' \"$HOME $(printf changed) \u00e9\nend",
            "WEBPROXY_USERNAME": "two words",
            "TR_TEST": "",
            "CONFIG": "/etc/openvpn/config file",
            "OVERRIDE_DNS_ACTIVE": "true",
            "OPENVPN_PASSWORD": "private",
            "TR_NOT-A-NAME": "invalid",
        }
        self.script.touch(mode=0o644)
        subprocess.run([sys.executable, PERSIST, self.script], env=env, check=True)
        self.assertEqual(stat.S_IMODE(self.script.stat().st_mode), 0o600)
        self.assertNotIn("OPENVPN_PASSWORD", self.script.read_text())
        self.assertNotIn("TR_NOT-A-NAME", self.script.read_text())
        shell = """
            source "$1"
            [[ $- == *x* ]] || exit 1
            exec "$2" -c 'import json, os; print(json.dumps(dict(os.environ)))'
        """
        result = subprocess.run(
            ["/bin/bash", "-exuc", shell, "hook", self.script, sys.executable],
            env={}, text=True, capture_output=True, check=True,
        )
        self.assertNotIn("secret", result.stderr)
        actual = json.loads(result.stdout)
        for name in ("TRANSMISSION_RPC_PASSWORD", "WEBPROXY_USERNAME", "TR_TEST",
                     "CONFIG", "OVERRIDE_DNS_ACTIVE"):
            self.assertEqual(actual[name], env[name])
