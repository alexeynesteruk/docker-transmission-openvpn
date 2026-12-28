"""Exercise the sourced NordVPN provider with only local API and CDN fixtures."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

PROVIDER = Path(__file__).resolve().parents[1] / "openvpn/nordvpn/configure-openvpn.sh"
API = "https://api.nordvpn.com/v1/servers"
CDN = "https://downloads.nordcdn.com/configs/files"
HOST = "us123.nordvpn.com"
UDP = "client\nproto udp\nremote 192.0.2.20 1194\n"
TCP = "client\nproto tcp-client\nremote 192.0.2.20 443\n"

# Bash functions prevent the sourced script from making real network calls.
RUN = r"""
set -e
ping() { return 1; }
dig() { return 1; }
curl() {
    local url="${!#}" output=
    printf '%s\n' "$url" >> "$REQUESTS"
    while (( $# )); do
        if [[ $1 == --output ]]; then output=$2; fi
        shift
    done
    case $url in
        */countries) printf '%s' "$COUNTRIES" ;;
        */groups) printf '%s' "$GROUPS_JSON" ;;
        */recommendations\?*) printf '%s' "$RECOMMENDATIONS" ;;
        */servers/*.ovpn)
            printf '%s' "$PROFILE" > "$output"
            return "$CDN_STATUS"
            ;;
        *) return 22 ;;
    esac
}
before=$PWD
source "$1"
[[ $- != *u* && ! -o pipefail && $PWD == "$before" ]]
printf '%s' "$OPENVPN_CONFIG"
"""


class NordVPN(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="vpn test ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.profile = self.home / (HOST + ".ovpn")
        self.requests = self.home / "requests"

    def configure(self, **values):
        self.requests.write_text("")
        env = {
            "PATH": os.environ["PATH"],
            "VPN_PROVIDER_HOME": str(self.home),
            "REQUESTS": str(self.requests),
            "COUNTRIES": json.dumps([{"code": "US", "name": "United States", "id": 228},
                                     {"code": "EE", "name": "Estonia", "id": 68}]),
            "GROUPS_JSON": json.dumps([{"identifier": "legacy_p2p", "title": "Peer to Peer"},
                                       {"identifier": "legacy_obfuscated_servers", "title": "Obfuscated"}]),
            "RECOMMENDATIONS": json.dumps([{"hostname": HOST}]),
            "PROFILE": UDP,
            "CDN_STATUS": "0",
            **values,
        }
        return subprocess.run(["bash", "-c", RUN, "startup", PROVIDER],
                              env=env, capture_output=True, text=True, timeout=5)

    def test_explicit_server_only_contacts_cdn_and_keeps_other_files(self):
        other = self.home / "custom.ovpn"
        other.write_text("mounted")
        result = self.configure(NORDVPN_SERVER=HOST.upper(), NORDVPN_PROTOCOL="TCP",
                                NORDVPN_COUNTRY="ignored", NORDVPN_CATEGORY="ignored", PROFILE=TCP)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, HOST)
        self.assertEqual(self.requests.read_text().splitlines(),
                         [f"{CDN}/ovpn_tcp/servers/{HOST}.tcp.ovpn"])
        self.assertEqual(self.profile.read_text(), TCP)
        self.assertEqual(other.read_text(), "mounted")

    def test_default_recommendation_uses_udp(self):
        result = self.configure()
        self.assertEqual(result.returncode, 0, result.stderr)
        recommend, download = self.requests.read_text().splitlines()
        self.assertIn("filters[servers_technologies][identifier]=openvpn_udp", recommend)
        self.assertEqual(download, f"{CDN}/ovpn_udp/servers/{HOST}.udp.ovpn")
        self.assertEqual(self.profile.read_text(), UDP)

    def test_filters_use_exact_ids_and_consistent_protocol(self):
        for country, category in (("us", "Peer to Peer"), ("United_States", "legacy_p2p"),
                                  ("United States", "p2p")):
            with self.subTest(country=country, category=category):
                result = self.configure(NORDVPN_COUNTRY=country, NORDVPN_CATEGORY=category,
                                        NORDVPN_PROTOCOL="openvpn_tcp", PROFILE=TCP)
                self.assertEqual(result.returncode, 0, result.stderr)
                countries, groups, recommend, download = self.requests.read_text().splitlines()
                self.assertEqual(countries, API + "/countries")
                self.assertEqual(groups, API + "/groups")
                self.assertIn("filters[country_id]=228", recommend)
                self.assertIn("filters[servers_groups][identifier]=legacy_p2p", recommend)
                self.assertIn("filters[servers_technologies][identifier]=openvpn_tcp", recommend)
                self.assertEqual(download, f"{CDN}/ovpn_tcp/servers/{HOST}.tcp.ovpn")

    def test_invalid_filters_or_recommendations_never_trigger_a_download(self):
        for values in [
            {"NORDVPN_COUNTRY": ".*"}, {"NORDVPN_CATEGORY": "unknown"},
            {"NORDVPN_PROTOCOL": "bogus"}, {"NORDVPN_SERVER": "../bad.nordvpn.com"},
            {"RECOMMENDATIONS": "[]"}, {"RECOMMENDATIONS": "<html>rate limited</html>"},
            {"RECOMMENDATIONS": '[{"hostname": null}]'},
            {"RECOMMENDATIONS": '[{"hostname":"us123.nordvpn.com/bad"}]'},
            {"RECOMMENDATIONS": '[{"hostname":"us123.nordvpn.com.example"}]'},
        ]:
            with self.subTest(values=values):
                result = self.configure(**values)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(CDN, self.requests.read_text())

    def test_failed_or_invalid_profile_keeps_last_good_config(self):
        self.profile.write_text("last good")
        for values in [{"CDN_STATUS": "22"}, {"PROFILE": ""}, {"PROFILE": TCP},
                       {"PROFILE": UDP + "proto tcp-client\n"},
                       {"PROFILE": UDP.replace("1194", "443 tcp")},
                       {"PROFILE": UDP.replace("1194", "65536")},
                       {"PROFILE": UDP.replace("udp", "udp-client")},
                       {"PROFILE": "<html>error</html>"}, {"PROFILE": UDP + "up hook.sh\n"}]:
            with self.subTest(values=values):
                result = self.configure(NORDVPN_SERVER=HOST, **values)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.profile.read_text(), "last good")
                self.assertFalse(list(self.home.glob(".nordvpn.*")))

    def test_remote_transport_can_match_protocol_and_address_family(self):
        profile = "client\r\nproto udp4\r\nremote 192.0.2.20 1194 udp4\r\nremote vpn.example ; backup\r\n"
        result = self.configure(NORDVPN_SERVER=HOST, PROFILE=profile)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_diagnostic_presets(self):
        for preset in ("1", "2", "4"):
            with self.subTest(preset=preset):
                result = self.configure(NORDVPN_TESTS=preset, PROFILE=UDP if preset == "1" else TCP)
                self.assertEqual(result.returncode, 0, result.stderr)
        result = self.configure(NORDVPN_TESTS="3", RECOMMENDATIONS="[]")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("country=EE category=legacy_obfuscated_servers protocol=tcp", result.stderr)
