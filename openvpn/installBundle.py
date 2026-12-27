"""Install PIA and IPVanish profiles and their certificate files from a ZIP."""

import argparse
import os
from pathlib import Path
import random
import re
import stat
import subprocess
import tempfile
import zipfile


DATA_TYPES = {'.ovpn', '.ca', '.cer', '.crt', '.cert', '.crl', '.der', '.pem', '.key', '.p12', '.pfx'}


def stage_bundle(archive, stage):
    # Preserve the flat layout expected by OPENVPN_CONFIG and certificate rebasing.
    profiles = []
    total = 0
    for member in archive.infolist():
        path = Path(member.filename)
        if member.is_dir() or '__MACOSX' in path.parts:
            continue
        if (path.is_absolute() or '..' in path.parts or '\\' in member.filename
                or not member.filename.isprintable()
                or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError('Unsafe path or non-regular file in OpenVPN bundle')
        if path.suffix.lower() == '.sh':
            raise ValueError('Unexpected script in OpenVPN bundle')
        if path.suffix.lower() not in DATA_TYPES or path.name.startswith('.'):
            continue
        total += member.file_size
        if member.file_size > 4 * 1024**2 or total > 128 * 1024**2:
            raise ValueError('OpenVPN bundle exceeds profile size limits')
        data = archive.read(member)
        name = path.name
        if path.suffix.lower() == '.ovpn':
            if not re.search(rb'(?m)^[ \t]*(?:--)?remote[ \t]+[^\s#;]+', data):
                raise ValueError(f'Missing remote in {name}')
            name = path.stem + '.ovpn'
            profiles.append(name)
        # Opening exclusively also rejects collisions after flattening.
        with (stage / name).open('xb') as output:
            output.write(data)

    if not profiles:
        raise ValueError('No OpenVPN profiles found in bundle')
    if 'default.ovpn' not in profiles:
        # Never select a stale default link or an unrelated mounted profile.
        (stage / 'default.ovpn').symlink_to(random.choice(profiles))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('home', type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--file', type=Path)
    source.add_argument('--url')
    args = parser.parse_args()

    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='.bundle-', dir=args.home) as directory:
        stage = Path(directory)
        bundle = args.file
        if args.url:
            bundle = stage / 'download.zip'
            print(f'Downloading OpenVPN bundle from {args.url}', flush=True)
            subprocess.run([
                'curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https',
                '--connect-timeout', '15', '--max-time', '120', '--cookie', '/dev/null',
                '-o', bundle, '--', args.url,
            ], check=True)

        # Read and validate the entire bundle before changing any existing file.
        with zipfile.ZipFile(bundle) as archive:
            stage_bundle(archive, stage)
        if args.url:
            bundle.unlink()
        # Publish the default only after its target and certificates are ready.
        for entry in sorted(stage.iterdir(), key=lambda item: item.name == 'default.ovpn'):
            entry.replace(args.home / entry.name)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Failed to install OpenVPN bundle: {error}')
