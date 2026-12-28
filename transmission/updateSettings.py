import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile


def coerce(value, default):
    if isinstance(default, bool):
        return {
            'true': True, 'yes': True, '1': True, 'on': True,
            'false': False, 'no': False, '0': False, 'off': False,
        }[value.strip().lower()]
    if isinstance(default, float):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError
        return number
    if isinstance(default, int):
        return int(value)
    if isinstance(default, str):
        return value
    raise ValueError


def parse_umask(value, current):
    # Transmission stores either a decimal number or an octal string.
    value = value.strip()
    mask = int(value, 8 if value.startswith('0') else 10)
    if not 0 <= mask <= 0o777:
        raise ValueError
    return format(mask, '03o') if isinstance(current, str) else mask


def apply_overrides(settings, defaults):
    # Follow the existing Transmission 4 spelling when adding missing keys.
    if (any('_' in key and key.replace('_', '-') in defaults for key in settings)
            and not any('-' in key and key in defaults for key in settings)):
        defaults = {key.replace('-', '_'): value for key, value in defaults.items()}

    # A partial settings file can lack important keys like bind-address-ipv4.
    # Use the defaults for type information without resetting unrelated UI settings.
    for setting, default in {**settings, **defaults}.items():
        if setting not in settings and setting.replace('-', '_') in settings:
            continue  # The existing underscore spelling is handled separately.
        key = setting.replace('_', '-')
        name = 'TRANSMISSION_' + key.upper().replace('-', '_')
        value = os.environ.get(name)
        if key in ('download-dir', 'incomplete-dir', 'watch-dir'):
            settings.setdefault(setting, default)
            if not value:
                continue  # userSetup.sh treats an empty directory override as unset.
        if value is None:
            continue
        try:
            if setting == 'umask':
                settings[setting] = parse_umask(value, settings.get(setting, default))
            else:
                expected = defaults.get(key, default)
                settings[setting] = coerce(value, expected)
                # Reject unusable ports before replacing the saved settings.
                if key == 'rpc-port' and not 1 <= settings[setting] <= 65535:
                    raise ValueError
        except (ValueError, KeyError):
            sys.exit(f'Invalid value for {name}')
        # String settings can include credentials, tokens or private URLs.
        print(f'Overriding {setting} from {name}')


def main():
    parser = argparse.ArgumentParser(description='Apply Transmission environment overrides')
    parser.add_argument('input_file', type=Path, help='Path to default settings.json')
    parser.add_argument('output_file', type=Path, help='Path to persistent settings.json')
    args = parser.parse_args()

    if not args.input_file.is_file():
        parser.error(f'Default settings file {args.input_file} does not exist')
    defaults = json.loads(args.input_file.read_text(encoding='utf-8'))
    try:
        contents = args.output_file.read_bytes()
    except FileNotFoundError:
        contents = b''
    if contents:
        try:
            settings = json.loads(contents)
            if not isinstance(settings, dict):
                raise ValueError
        except ValueError:
            sys.exit(f'Invalid settings.json at {args.output_file}. Repair it or move it '
                     'aside to regenerate defaults. Check RPC credentials before restarting.')
        print('Using existing settings.json', args.output_file)
    else:
        print('Generating settings.json from environment and defaults', args.input_file)
        settings = defaults.copy()

    apply_overrides(settings, defaults)

    # Write privately and replace only once the whole configuration is ready.
    temp = tempfile.NamedTemporaryFile(mode='w', dir=args.output_file.parent, delete=False)
    try:
        with temp:
            json.dump(settings, temp, indent=4, allow_nan=False)
            temp.write('\n')
        os.replace(temp.name, args.output_file)
    finally:
        Path(temp.name).unlink(missing_ok=True)


if __name__ == '__main__':
    main()
