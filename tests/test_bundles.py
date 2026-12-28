"""Test PIA and IPVanish installers with local ZIPs and an isolated curl stub."""

from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile


VPN = Path(__file__).resolve().parents[1] / "openvpn"
PROFILE = 'client\nremote vpn.example 1194\nca "CA File.crt"\n'


class BundleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="bundle test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "provider"
        self.home.mkdir()
        self.bundle = self.root / "local configs.zip"
        self.default = self.home / "default.ovpn"
        self.calls = self.root / "calls"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("dirname", "cp"):
            (self.bin / name).symlink_to(shutil.which(name))
        (self.bin / "python3").symlink_to(sys.executable)
        curl = self.bin / "curl"
        curl.write_text('''#!/bin/bash
printf '%s\\n' "$@" >> "$CALLS"
while [[ $1 != -o ]]; do shift || exit 1; done
cp "$DOWNLOAD" "$2"
exit "${CURL_STATUS:-0}"
''')
        curl.chmod(0o700)

    def archive(self, entries):
        with zipfile.ZipFile(self.bundle, "w", zipfile.ZIP_DEFLATED) as output:
            for name, content in entries.items():
                output.writestr(name, content)

    def install(self, provider="pia", success=True, **variables):
        script = VPN / provider / "configure-openvpn.sh"
        result = subprocess.run(
            [shutil.which("bash"), "-ec", 'source "$1"', "startup", script],
            env={"PATH": str(self.bin), "VPN_PROVIDER_HOME": str(self.home),
                 "CALLS": str(self.calls), "DOWNLOAD": str(self.bundle), **variables},
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertFalse(list(self.home.glob(".bundle-*")))

    def test_downloads_use_expected_urls_and_reject_http_errors(self):
        self.archive({"one.ovpn": PROFILE, "CA File.crt": "certificate"})
        for provider, options, url in [
            ("pia", {}, "https://www.privateinternetaccess.com/openvpn/openvpn.zip"),
            ("pia", {"PIA_OPENVPN_CONFIG_BUNDLE": "openvpn-strong-tcp"},
             "https://www.privateinternetaccess.com/openvpn/openvpn-strong-tcp.zip"),
            ("ipvanish", {}, "https://configs.ipvanish.com/openvpn/v2.6.0-0/configs.zip"),
        ]:
            with self.subTest(url=url):
                self.install(provider, **options)
                calls = self.calls.read_text().splitlines()
                self.assertIn("--fail", calls)
                self.assertIn(url, calls)
                self.assertEqual(self.default.read_text(), PROFILE)
                self.default.unlink()
                self.default.write_text("preserve on failure")
                self.install(provider, success=False, CURL_STATUS="22", **options)
                self.assertEqual(self.default.read_text(), "preserve on failure")
                self.calls.unlink()

    def test_custom_bundle_keeps_relative_certificates_and_unrelated_files(self):
        unrelated = self.home / "mounted.ovpn"
        unrelated.write_text("mounted")
        # Older versions could leave a circular link across restarts.
        self.default.symlink_to("default.ovpn")
        for name in ("first", "second"):
            self.archive({f"profiles/{name}.ovpn": PROFILE, "certs/CA File.crt": "certificate",
                          "certs/crl.pem": "revocation list", "README.txt": "not a profile"})
            self.install(PIA_CUSTOM_BUNDLE=str(self.bundle))
            self.assertFalse(self.calls.exists())
            self.assertEqual(self.default.resolve(), self.home.resolve() / f"{name}.ovpn")
            self.assertEqual(unrelated.read_text(), "mounted")
            self.assertEqual((self.home / "CA File.crt").read_text(), "certificate")
            self.assertEqual((self.home / "crl.pem").read_text(), "revocation list")
            self.assertEqual(self.default.stat().st_mode & 0o777, 0o600)
            self.assertFalse((self.home / "README.txt").exists())
            self.assertTrue(self.bundle.is_file())
            subprocess.run([sys.executable, VPN / "modifyConfig.py", self.default],
                           capture_output=True, check=True)
            self.assertIn(f'ca "{self.home}/CA File.crt"', self.default.read_text())

    def test_archive_default_remains_a_regular_profile(self):
        self.archive({"default.ovpn": PROFILE, "CA File.crt": "certificate"})
        self.install()
        self.assertFalse(self.default.is_symlink())
        self.assertEqual(self.default.read_text(), PROFILE)

    def test_private_copy_resolves_client_credentials_in_original_directory(self):
        # Read-only mounts are copied to /run/openvpn before modification.
        active = self.root / "active.ovpn"
        keys = self.home / "keys"
        keys.mkdir()
        for option, filename in (("cert", "client.crt"), ("key", "client key.pem"), ("extra-certs", "chain.pem"),
                                 ("pkcs12", "bundle.p12"), ("tls-crypt-v2", "client.key")):
            with self.subTest(option=option):
                credential = keys / filename
                credential.touch()
                active.write_text(f'client\n{option} "keys/{filename}"\n')
                subprocess.run([sys.executable, VPN / "modifyConfig.py", active,
                                "--directory", self.home], capture_output=True, check=True)
                self.assertIn(f'{option} "{credential}"\n', active.read_text())

    def test_invalid_archive_or_member_cannot_replace_scripts_or_profiles(self):
        script = self.home / "configure-openvpn.sh"
        script.write_text("original")
        config = self.home / "first.ovpn"
        config.write_text("original")
        symlink = zipfile.ZipInfo("link.crt")
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in [{"configure-openvpn.sh": "modified"}, {"../outside.ovpn": PROFILE},
                      {"second.ovpn": "<html>error</html>"}, {"nested/first.ovpn": PROFILE},
                      {symlink: "configure-openvpn.sh"}]:
            with self.subTest(entry=next(iter(extra))):
                self.archive({"first.ovpn": PROFILE, **extra})
                self.install(success=False)
                self.assertEqual(script.read_text(), "original")
                self.assertEqual(config.read_text(), "original")
                self.assertFalse((self.root / "outside.ovpn").exists())
        self.archive({"ca.crt": "no profiles"})
        self.install(success=False)
        self.bundle.write_text("not a zip")
        self.install(success=False)
        self.assertEqual(set(self.home.iterdir()), {script, config})

    def test_bad_local_bundle_or_name_does_not_download_a_different_config(self):
        self.install(success=False, PIA_CUSTOM_BUNDLE=str(self.bundle))
        self.install(success=False, PIA_OPENVPN_CONFIG_BUNDLE="../other")
        self.assertFalse(self.calls.exists())
