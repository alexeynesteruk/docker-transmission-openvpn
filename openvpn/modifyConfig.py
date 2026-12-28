"""Update an OpenVPN profile without rewriting inline credentials or keys."""

import argparse
import errno
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


def enabled(option):
    return os.environ.get("CONFIG_MOD_" + option, "1") == "1"


def rebase_path(option, arguments, directory):
    # Support both filenames relative to the provider and legacy absolute paths.
    parts = shlex.split(arguments, comments=True)
    if not parts:
        raise ValueError(f"Missing file path for {option}")
    source = Path(parts[0])
    if parts[0] == "[inline]" or (source.is_absolute() and source.exists()):
        return f"{option} {arguments}"
    # Leave viable subdirectories intact. Some old profiles refer to a
    # provider's build path, but ship all certificates in one directory.
    path = directory / source
    if not path.exists():
        path = directory / source.name
    path = str(path)
    if not re.fullmatch(r"[a-zA-Z0-9_./-]+", path):
        path = '"' + path.replace('\\', '\\\\').replace('"', '\\"') + '"'
    # tls-auth accepts a key direction, crl-verify accepts a directory flag.
    suffix = ""
    if len(parts) > 1:
        if ((option == "tls-auth" and parts[1] in ("0", "1")) or
                (option == "crl-verify" and parts[1] == "dir")):
            suffix = " " + parts[1]
    return f"{option} {path}{suffix}"


def modify(profile, directory):
    # Replace complete directives only, including indented and repeated options.
    replace = {}
    if enabled("PING"):
        replace.update({"inactive": "3600", "ping": "10", "ping-exit": "60",
                        "ping-restart": None, "ping-timer-rem": None, "keepalive": None})
    if enabled("RESOLV_RETRY"):
        replace["resolv-retry"] = "15"
    verbosity = os.environ.get("CONFIG_MOD_VERBOSITY") or "3"
    if not re.fullmatch(r"[0-9]+", verbosity):
        raise ValueError("CONFIG_MOD_VERBOSITY must be a nonnegative integer")
    if int(verbosity):
        replace["verb"] = str(min(int(verbosity), 9))
    if enabled("REMAP_USR1"):
        replace["remap-usr1"] = "SIGTERM"

    lines = []
    inline = None
    status = None
    directives = {}
    for line in profile.splitlines():
        stripped = line.strip()
        if inline:
            lines.append(line)
            if stripped == f"</{inline}>":
                inline = None
            continue
        tag = re.fullmatch(r"<([\w-]+)>", stripped)
        if tag and tag[1] != "connection":
            inline = tag[1]
        if enabled("FAILURE_SCRIPT") and line.startswith("; status "):
            status = line[len("; status "):]
            continue

        parts = stripped.split(maxsplit=1)
        option = parts[0].removeprefix("--") if parts else ""
        args = parts[1] if len(parts) == 2 else ""
        if option in ("cipher", "data-ciphers", "data-ciphers-fallback", "ncp-ciphers", "ncp-disable"):
            directives[option] = args
        if option in replace or option == "ncp-disable":
            continue
        # The container hooks manage DNS. The host resolvconf helper often
        # referenced by provider profiles is unavailable in this image.
        if option in ("up", "down") and enabled("RESOLV_CONF_SCRIPTS"):
            command = shlex.split(args, comments=True)
            if command and command[0].split()[0] == "/etc/openvpn/update-resolv-conf":
                continue
        if option == "auth-user-pass" and enabled("USERPASS") and args != "[inline]":
            line = "auth-user-pass /config/openvpn-credentials.txt"
        elif ((option in ("ca", "crl-verify", "cert", "key", "pkcs12", "extra-certs") and enabled("CA_CERTS")) or
              (option in ("tls-crypt", "tls-crypt-v2", "tls-auth") and enabled("TLS_CERTS"))):
            line = rebase_path(option, args, directory)
        lines.append(line)

    if inline:
        raise ValueError(f"Unclosed inline <{inline}> block")
    if "ncp-disable" in directives:
        # OpenVPN 2.6 removed this switch. Keep the explicitly selected cipher
        # for peers without negotiation and respect existing data-cipher lists.
        cipher = directives.get("cipher", "").split()
        if not cipher:
            raise ValueError("Legacy ncp-disable requires an explicit cipher")
        if not {"data-ciphers", "ncp-ciphers"} & directives.keys():
            lines.append("data-ciphers " + cipher[0])
        if "data-ciphers-fallback" not in directives:
            lines.append("data-ciphers-fallback " + cipher[0])

    lines.extend(f"{name} {value}" for name, value in replace.items() if value is not None)
    if enabled("FAILURE_SCRIPT"):
        status = "failure" if status in ("unknown", "failure") else "unknown"
        lines.append(f"; status {status}")
    return "\n".join(lines) + "\n", status


def write_profile(path, content):
    # Stage updates privately, including for profiles containing inline keys.
    payload = content.encode(errors="surrogateescape")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        try:
            temp.write(payload)
            temp.close()
            try:
                os.replace(temp.name, path)
            except OSError as exc:
                # A writable Docker file mount cannot be renamed over.
                if exc.errno != errno.EBUSY:
                    raise
                path.write_bytes(payload)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--success", action="store_true")
    parser.add_argument("--directory", type=Path, help="Original profile directory for read-only mounts")
    args = parser.parse_args()
    path = args.profile
    profile = path.read_text(errors="surrogateescape")
    if args.success:
        # Only the final comment is ours. Never touch text inside inline data.
        if profile.endswith(("; status unknown\n", "; status failure\n")):
            updated = re.sub(r"^; status (?:unknown|failure)\n\Z", "; status success\n", profile, flags=re.M)
            if updated != profile:
                write_profile(path, updated)
        return

    if not profile.strip():
        raise SystemExit(f"Empty OpenVPN config: {path}")
    print(f"Modifying {path} for use in this container", flush=True)
    updated, status = modify(profile, args.directory or path.parent)
    write_profile(path, updated)

    script = path.with_name("config-failure.sh")
    if status == "failure" and os.access(script, os.X_OK):
        subprocess.run([script, path], check=True)


if __name__ == "__main__":
    main()
