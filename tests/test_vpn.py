"""Offline regression tests for the OpenVPN entry point and lifecycle hooks."""

import errno
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from openvpn import modifyConfig


PROJECT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")


class ProfileTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.directory = Path("/etc/openvpn/custom")

    def test_preserves_inline_data_comments_and_unrelated_directives(self):
        unchanged = (
            "# auth-user-pass example\n"
            "remote server.ca 1234\n"
            "auth-user-pass-verify /usr/local/bin/test via-env\n"
            "<auth-user-pass>\nuser\nping 2\n</auth-user-pass>\n"
            "<key>\nca text\n</key>\n"
        )
        profile = unchanged + '  ca "other/CA Name.crt"\r\ntls-crypt /old/key\nauth-user-pass'
        updated, _ = modifyConfig.modify(profile, self.directory)
        self.assertIn(unchanged, updated)
        self.assertIn('ca "/etc/openvpn/custom/CA Name.crt"\n', updated)
        self.assertIn("tls-crypt /etc/openvpn/custom/key\n", updated)
        self.assertIn("auth-user-pass /config/openvpn-credentials.txt\n", updated)

    def test_rebase_revocation_lists_and_preserve_existing_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "provider"
            keys = directory / "keys"
            keys.mkdir(parents=True)
            (keys / "shared.key").touch()
            valid = Path(tmp) / "shared.crt"
            valid.touch()
            profile = (f'ca {valid}\ncrl-verify crl.rsa.2048.pem\n'
                       'tls-auth keys/shared.key 1\ncrl-verify revoked dir\n')
            updated, _ = modifyConfig.modify(profile, directory)
            self.assertIn(f"ca {valid}\n", updated)
            self.assertIn(f"crl-verify {directory}/crl.rsa.2048.pem\n", updated)
            self.assertIn(f"crl-verify {directory}/revoked dir\n", updated)
            self.assertIn(f"tls-auth {keys}/shared.key 1\n", updated)

    def test_legacy_cipher_and_idempotent_options(self):
        profile = "client\ncipher AES-256-CBC\nncp-disable\n ping 25\nkeepalive 10 20\nverb 1"
        first, status = modifyConfig.modify(profile, self.directory)
        self.assertEqual(status, "unknown")
        second, status = modifyConfig.modify(first, self.directory)
        self.assertEqual(status, "failure")
        self.assertEqual(second, first.replace("; status unknown", "; status failure"))
        self.assertNotIn("ncp-disable", second)
        self.assertNotIn("keepalive", second)
        for directive in ("data-ciphers AES-256-CBC", "data-ciphers-fallback AES-256-CBC",
                          "ping 10", "ping-exit 60", "verb 3", "remap-usr1 SIGTERM"):
            self.assertEqual(second.splitlines().count(directive), 1)
        with self.assertRaises(ValueError):
            modifyConfig.modify("client\nncp-disable", self.directory)

    def test_modifications_can_be_disabled(self):
        profile = "auth-user-pass\nverb 4\nping 30\n"
        for key in ("PING", "USERPASS", "VERBOSITY", "RESOLV_RETRY", "REMAP_USR1", "FAILURE_SCRIPT"):
            os.environ[f"CONFIG_MOD_{key}"] = "0"
        self.assertEqual(modifyConfig.modify(profile, self.directory), (profile, None))

    def test_numeric_verbosity_clamped_and_invalid_input_rejected(self):
        for setting, expected in (("1", 1), ("6", 6), ("12", 9), ("0", 2)):
            os.environ["CONFIG_MOD_VERBOSITY"] = setting
            updated, _ = modifyConfig.modify("verb 2\n", self.directory)
            self.assertIn(f"verb {expected}", updated.splitlines())
        os.environ["CONFIG_MOD_VERBOSITY"] = "3\nscript-security 3"
        with self.assertRaises(ValueError):
            modifyConfig.modify("client\n", self.directory)

    def test_remove_only_incompatible_dns_hooks(self):
        incompatible = ('  up /etc/openvpn/update-resolv-conf\n'
                        'down "/etc/openvpn/update-resolv-conf"\n')
        custom = ('up /scripts/private-dns.sh\n'
                  'down /etc/openvpn/update-resolv-conf-custom\n')
        profile = incompatible + custom
        updated, _ = modifyConfig.modify(profile, self.directory)
        self.assertNotIn(incompatible, updated)
        self.assertIn(custom, updated)
        os.environ["CONFIG_MOD_RESOLV_CONF_SCRIPTS"] = "0"
        self.assertIn(incompatible, modifyConfig.modify(profile, self.directory)[0])

    def test_writable_bind_mount(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "default.ovpn"
            path.write_text("client")
            with patch("os.replace", side_effect=OSError(errno.EBUSY, "mountpoint")):
                modifyConfig.write_profile(path, "client\nverb 3\n")
            self.assertEqual(path.read_text(), "client\nverb 3\n")
            self.assertEqual(list(path.parent.iterdir()), [path])


@unittest.skipUnless(
    BASH and subprocess.run([BASH, "-c", "(( BASH_VERSINFO[0] >= 4 ))"]).returncode == 0,
    "Container scripts require Bash 4 or newer",
)
class VpnTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vpn = self.root / "etc/openvpn"
        self.profile = self.vpn / "custom/default.ovpn"
        self.profile.parent.mkdir(parents=True)
        self.profile.write_text("client\nauth-user-pass\n")
        self.events = self.root / "events"
        self.dns = self.root / "etc/resolv.conf"
        self.dns.write_text("nameserver 127.0.0.11\n")
        self.env = {
            "PATH": str(self.root / "bin"),
            "TMPDIR": str(self.root),
            "OPENVPN_PROVIDER": "Custom", "OPENVPN_USERNAME": "user",
            "OPENVPN_PASSWORD": r"test\na%b", "TRANSMISSION_RPC_PORT": "9091",
            "PEER_DNS": "true", "PEER_DNS_PIN_ROUTES": "true", "dev": "tun9",
            "EVENTS": str(self.events),
        }
        # Only explicitly admitted programs are available to the entry point.
        (self.root / "bin").mkdir()
        for name in ("awk", "cat", "chmod", "cp", "grep", "mkdir", "mktemp", "mv", "rm", "sort", "unzip"):
            (self.root / "bin" / name).symlink_to(shutil.which(name))
        (self.root / "bin/python3").symlink_to(sys.executable)
        for name in ("start.sh", "utils.sh", "tunnelUp.sh", "tunnelDown.sh", "fetch-external-configs.sh",
                     "modify-openvpn-config.sh", "persistEnvironment.py", "modifyConfig.py"):
            source = (PROJECT / "openvpn" / name).read_text()
            mounted = re.sub(r"(?<![\w/])/(etc|config|run|opt|data|sbin|scripts|dev/net|usr/lib)(?=/|\s|$)",
                             lambda match: str(self.root) + match[0], source)
            self.install("etc/openvpn/" + name, mounted.replace("#!/bin/bash", "#!" + BASH))
        self.stub("nslookup", "exit 0")
        self.stub("stat", 'echo "${NETNS:-4026532354}"')
        self.stub("openvpn", 'printf "%s\\n" "$@" >> "$EVENTS"')
        self.stub("sed", "exit 0")  # UFW image customization
        self.stub("ufw", 'echo "ufw $*" >> "$EVENTS"')
        self.stub("ip", '''echo "ip $*" >> "$EVENTS"
case "$*" in
    "-4 route show default") echo "default via 172.17.0.1 dev eth0";;
    "-4 route show dev eth0 scope link") echo "172.17.0.0/16 dev eth0";;
    *) exit "${IP_STATUS:-0}";;
esac''')
        self.stub("curl", '''[[ $1 == -*f* ]] || exit 90
while [[ $1 != -o ]]; do shift || exit 91; done
cp "$DOWNLOAD" "$2"
exit "${CURL_STATUS:-0}"''')
        for app in ("transmission", "privoxy"):
            for action in ("start", "stop"):
                self.stub(f"{'etc' if app == 'transmission' else 'opt'}/{app}/{action}.sh",
                          f'echo "{app} {action}" >> "$EVENTS"\n'
                          f'[[ "$FAIL" != "{app} {action}" ]]')

    def install(self, name, contents):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
        path.chmod(0o700)
        return path

    def stub(self, name, contents):
        self.install(name if "/" in name else "bin/" + name, f"#!{BASH}\n{contents}\n")

    def invoke(self, script="start.sh", fail=False, **env):
        result = subprocess.run([self.vpn / script], env={**self.env, **env}, cwd=self.root,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode != 0, fail, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_host_network_rejected_before_route_or_firewall_changes(self):
        log = self.invoke(fail=True, NETNS="4026531840", ENABLE_UFW="true")
        self.assertIn("Host networking is unsupported", log)
        self.assertFalse(self.events.exists())

    def test_credentials_private_literal_and_reloaded_on_restart(self):
        self.install("run/secrets/rpc_creds", "user rpc\r\nsome$secret%!\\xyz\r\n")
        for _ in range(2):
            log = self.invoke(DEBUG="true")
            self.assertNotIn(self.env["OPENVPN_PASSWORD"], log)
            self.assertNotIn("some$secret", log)
            vpn = self.root / "config/openvpn-credentials.txt"
            rpc = self.root / "config/transmission-credentials.txt"
            self.assertEqual(vpn.read_text(), "user\ntest\\na%b\n")
            self.assertEqual(rpc.read_text(), "user rpc\nsome$secret%!\\xyz\n")
            for path in (rpc, vpn):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("some$secret", (self.root / "etc/transmission/environment-variables.sh").read_text())

    def test_endpoint_rotation_stale_state_and_explicit_profile(self):
        for name in ("a", "b c", "d"):
            self.install(f"etc/openvpn/custom/{name}.ovpn", "client\n")
        self.install("data/openvpn/OPENVPN_CONFIG", "stale,entry")
        for endpoint in ("a", "b c", "d", "a"):
            self.invoke(OPENVPN_CONFIG="a, b c,d", OPENVPN_CONFIG_SEQUENTIAL="true")
            self.assertIn(f"/{endpoint}.ovpn", self.events.read_text())
            self.events.unlink()
        self.invoke(OPENVPN_CONFIG="  d  ")
        self.assertIn("/d.ovpn", self.events.read_text())

    def test_mounted_cyberghost_profile(self):
        self.install("etc/openvpn/cyberghost/default.ovpn", "client\ncipher AES-256-CBC\nncp-disable\n")
        self.invoke(OPENVPN_PROVIDER="CyberGhost")
        self.assertIn("/cyberghost/default.ovpn", self.events.read_text())

    def test_read_only_profile(self):
        self.profile.write_text("client\nca ca.crt\n")
        self.profile.chmod(0o400)
        if os.access(self.profile, os.W_OK):
            self.skipTest("This user can write to read-only files")
        self.invoke()
        copy = self.root / "run/openvpn/active.ovpn"
        self.assertEqual(self.profile.read_text(), "client\nca ca.crt\n")
        self.assertIn(f"ca {self.profile.parent}/ca.crt", copy.read_text())
        self.assertIn(str(copy), self.events.read_text())

    def test_mounted_setup_requires_explicit_selection(self):
        self.install("etc/openvpn/custom/configure-openvpn.sh", 'echo setup >> "$EVENTS"\n')
        self.invoke()
        self.invoke(VPN_CONFIG_SOURCE="custmo", fail=True)
        self.assertNotIn("setup", self.events.read_text())
        self.invoke(VPN_CONFIG_SOURCE="internal")
        self.assertIn("setup", self.events.read_text())

    def test_invalid_watchdog_configuration_stops_startup(self):
        monitor = (PROJECT / "scripts/selfheal.sh").read_text()
        self.install("etc/scripts/selfheal.sh", monitor.replace("#!/bin/bash", "#!" + BASH)
                     .replace("/etc/openvpn/", f"{self.vpn}/"))
        log = self.invoke(SELFHEAL="true", SELFHEAL_INTERVAL="0s", fail=True)
        self.assertIn("Invalid SELFHEAL_INTERVAL", log)
        self.assertFalse(self.events.exists())
        self.invoke(SELFHEAL="False", SELFHEAL_INTERVAL="0s")
        self.assertIn("--config", self.events.read_text())

    def test_missing_profile_or_invalid_input_aborts_before_openvpn(self):
        self.profile.unlink()
        self.invoke(fail=True)
        self.assertFalse(self.profile.exists())
        self.invoke(fail=True, OPENVPN_PROVIDER="../invalid")
        self.invoke(fail=True, OPENVPN_CONFIG="../invalid")
        self.invoke(fail=True, OPENVPN_PROVIDER="**None**")
        self.assertFalse(self.events.exists())

    def test_url_only_and_failed_download(self):
        self.env.update(OPENVPN_PROVIDER="**None**", OPENVPN_CONFIG_URL="https://example.invalid/profile",
                        DOWNLOAD=str(self.profile))
        self.invoke(fail=True, CURL_STATUS="22")
        self.assertFalse(self.events.exists())
        self.assertFalse((self.profile.parent / "downloaded_config.ovpn").exists())
        self.invoke()
        self.assertIn("/downloaded_config.ovpn", self.events.read_text())

    def test_external_provider_archive(self):
        archive = self.root / "bundle.zip"
        self.env.update(OPENVPN_PROVIDER="example", DOWNLOAD=str(archive))
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("config-main/openvpn/example/default.ovpn", "client\n")
            bundle.writestr("config-main/openvpn/example/configure-openvpn.sh", 'echo setup >> "$EVENTS"\n')
        self.invoke(fail=True, CURL_STATUS="22")
        self.invoke()
        self.assertIn("/example/default.ovpn", self.events.read_text())
        self.assertIn("setup", self.events.read_text())
        self.events.unlink()
        self.invoke(GITHUB_CONFIG_SOURCE_REPO="someone/example")
        self.assertNotIn("setup", self.events.read_text())

    def test_executable_external_setup_does_not_skip_refresh_on_restart(self):
        archive = self.root / "bundle.zip"
        self.env.update(OPENVPN_PROVIDER="example", DOWNLOAD=str(archive))
        setup = zipfile.ZipInfo("main/openvpn/example/configure-openvpn.sh")
        setup.external_attr = 0o100755 << 16
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("main/openvpn/example/default.ovpn", "client\n")
            bundle.writestr(setup, 'echo setup >> "$EVENTS"\n')
        self.invoke()
        self.assertIn("setup", self.events.read_text())
        self.assertTrue(os.access(self.vpn / "example/configure-openvpn.sh", os.X_OK))
        self.events.unlink()
        self.invoke(fail=True, CURL_STATUS="22")
        self.assertFalse(self.events.exists())

    def test_clone_fallback_requires_same_provider_repository_and_revision(self):
        # Use real Git for the checkout and archive, with fetch confined to
        # a disposable on-disk repository for the entire test.
        git = shutil.which("git")
        repo = self.root / "source"
        profile = repo / "openvpn/example/default.ovpn"
        profile.parent.mkdir(parents=True)
        profile.write_text("client\nremote test.invalid\n")
        for args in (["init", "-q", "-b", "main"], ["add", "."],
                     ["-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                      "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"]):
            subprocess.run([git, *args], cwd=repo, check=True,
                           env={"PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
                                "GIT_CONFIG_GLOBAL": "/dev/null"})
        self.stub("git", '''if [[ $3 == fetch ]]; then
    [[ $OFFLINE != true ]] || exit 1
    exec "$GIT_BIN" -C "$2" fetch --depth 1 -- "file://$SOURCE" "$8"
fi
exec "$GIT_BIN" "$@"''')
        self.env.update(OPENVPN_PROVIDER="example", VPN_CONFIG_SOURCE_TYPE="github_clone",
                        GIT_BIN=git, SOURCE=str(repo), GIT_CONFIG_GLOBAL="/dev/null",
                        GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
        self.invoke(fail=True, OFFLINE="true")
        self.invoke()
        installed = self.vpn / "example/default.ovpn"
        installed.write_text("stale")
        self.env["OFFLINE"] = "true"
        self.assertIn("Using cached profiles", self.invoke())
        self.assertIn("remote test.invalid", installed.read_text())
        self.invoke(fail=True, GITHUB_CONFIG_SOURCE_REVISION="other")
        self.invoke(fail=True, GITHUB_CONFIG_SOURCE_REPO="another/repo")
        self.invoke(fail=True, OPENVPN_PROVIDER="other")

    def test_ovpn_uses_external_setup(self):
        archive = self.root / "ovpn.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("main/openvpn/ovpn/configure-openvpn.sh", 'OPENVPN_CONFIG=sweden\n')
            bundle.writestr("main/openvpn/ovpn/sweden.ovpn", "client\n")
            bundle.writestr("main/openvpn/ovpn/default.ovpn", "client\n")
        self.invoke(OPENVPN_PROVIDER="OVPN", DOWNLOAD=str(archive))
        self.assertIn("/ovpn/sweden.ovpn", self.events.read_text())

    def test_vyprvpn_random_default_and_legacy_filenames(self):
        archive = self.root / "vyprvpn.zip"
        names = ("United Kingdom", "USA - New York")
        with zipfile.ZipFile(archive, "w") as bundle:
            for name in names:
                bundle.writestr(f"main/openvpn/vyprvpn/{name}.ovpn", "client\n")
        self.env.update(OPENVPN_PROVIDER="VyprVPN", DOWNLOAD=str(archive))
        self.invoke()
        self.assertTrue(any(f"/vyprvpn/{name}.ovpn" in self.events.read_text() for name in names))
        for name, suffix in zip(names, ("-128", "-256")):
            self.events.unlink()
            self.invoke(OPENVPN_CONFIG=name + suffix)
            self.assertIn(f"/vyprvpn/{name}.ovpn", self.events.read_text())
        self.events.unlink()
        self.invoke(OPENVPN_CONFIG="missing-256", fail=True)
        self.assertFalse(self.events.exists())

    def test_firewall_port_ranges_and_local_network(self):
        self.invoke(ENABLE_UFW="true", TRANSMISSION_PEER_PORT_RANDOM_ON_START="true",
                    UFW_ALLOW_GW_NET="true", LOCAL_NETWORK="192.168.0.0/24", UFW_EXTRA_PORTS="8080,8010")
        events = self.events.read_text()
        for protocol in ("tcp", "udp"):
            self.assertIn(f"ufw allow 49152:65535/{protocol}", events)
        self.assertIn("ufw allow from 172.17.0.0/16 to any port 9091", events)
        self.assertIn("ufw allow from 192.168.0.0/24 to any port 8010", events)
        self.assertIn("ip route replace 192.168.0.0/24 via 172.17.0.1 dev eth0", events)

    def test_hook_dns_restore_and_status(self):
        self.invoke()
        self.invoke("tunnelUp.sh", foreign_option_1="dhcp-option DNS 10.1.0.1",
                    foreign_option_2="dhcp-option DOMAIN vpn.example")
        self.assertIn("ip route replace 10.1.0.1 dev tun9", self.events.read_text())
        self.assertIn("domain vpn.example\nnameserver 10.1.0.1\n", self.dns.read_text())
        self.assertIn("; status success", self.profile.read_text())
        self.invoke("tunnelDown.sh")
        self.assertEqual("nameserver 127.0.0.11\n", self.dns.read_text())
        self.assertTrue(self.events.read_text().endswith("transmission stop\nprivoxy stop\n"))

    def test_route_up_leaves_unmanaged_status_comments_untouched(self):
        for option in ({"MODIFY_CHOSEN_CONFIG": "false"}, {"CONFIG_MOD_FAILURE_SCRIPT": "0"}):
            with self.subTest(option=option):
                profile = "client\n; status unknown\n"
                self.profile.write_text(profile)
                self.invoke(**option)
                before = self.profile.read_text()
                if "MODIFY_CHOSEN_CONFIG" in option:
                    self.assertEqual(before, profile)
                else:
                    # Simulate a post-config hook leaving a status line at EOF.
                    before += "; status failure\n"
                    self.profile.write_text(before)
                self.invoke("tunnelUp.sh")
                self.assertEqual(self.profile.read_text(), before)

    def test_dns_override_persists_and_ignores_partial_matches(self):
        self.invoke(OVERRIDE_DNS_1="10.1.0.2", NOT_OVERRIDE_DNS="ignored")
        self.invoke("tunnelUp.sh", foreign_option_1="dhcp-option DNS 10.1.0.1")
        self.assertEqual("nameserver 10.1.0.2\n", self.dns.read_text())
        self.assertNotIn("ip route", self.events.read_text())

    def test_failed_route_or_daemon_start_rolls_back(self):
        self.invoke()
        for fail in ("ip", "transmission start", "privoxy start"):
            self.events.write_text("")
            self.invoke("tunnelUp.sh", fail=True, FAIL=fail, IP_STATUS="1" if fail == "ip" else "0",
                        foreign_option_1="dhcp-option DNS 10.1.0.1")
            events = self.events.read_text()
            self.assertTrue(events.endswith("transmission stop\nprivoxy stop\n"))
            if fail == "ip":
                self.assertNotIn("transmission start", events)
            if fail == "transmission start":
                self.assertNotIn("privoxy start", events)
            self.assertNotIn("; status success", self.profile.read_text())
            self.assertEqual("nameserver 127.0.0.11\n", self.dns.read_text())
