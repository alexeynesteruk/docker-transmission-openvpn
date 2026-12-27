"""Dual-stack TCP and UDP echo probes for the isolated smoke test."""
import os
from pathlib import Path
import select
import socket
import sys
import time


PORT = 51888


def serve(target):
    with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as tcp, \
            socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as udp, \
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as session:
        for listener in (tcp, udp):
            listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            listener.bind(('::', PORT))
        tcp.listen()
        # Pin the reply address so conntrack observes an established flow.
        session.bind((target, PORT + 1))
        Path('/tmp/echo-ready').touch()
        while True:
            ready, _, _ = select.select([tcp, udp, session], [], [])
            if tcp in ready:
                client, _ = tcp.accept()
                with client:
                    client.sendall(client.recv(1))
            for listener in (udp, session):
                if listener in ready:
                    data, addr = listener.recvfrom(1)
                    if data == b'!':
                        Path('/tmp/egress-leaked').touch()
                    listener.sendto(data, addr)


def established(target):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        sock.connect((target, PORT + 1))
        sock.send(b'x')
        if sock.recv(1) != b'x':
            raise SystemExit('Failed to establish test session')
        Path('/tmp/session-ready').touch()
        while not Path('/tmp/route-changed').exists():
            time.sleep(0.05)
        try:
            sock.send(b'!')
        except PermissionError:
            pass
        Path('/tmp/session-done').touch()


def probe(expected, address):
    family = socket.AF_INET6 if ':' in address else socket.AF_INET
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        with socket.socket(family, kind) as sock:
            sock.settimeout(0.5 if expected == 'blocked' else 3)
            try:
                if kind == socket.SOCK_STREAM:
                    sock.connect((address, PORT))
                    if expected == 'blocked':
                        raise SystemExit(f'Unexpected TCP connection to {address}')
                    sock.sendall(b'x')
                else:
                    sock.sendto(b'x' if expected == 'allowed' else b'!', (address, PORT))
                if sock.recv(1) != b'x' or expected != 'allowed':
                    raise SystemExit(f'Unexpected {kind.name} response from {address}')
            # Linux can report a local OUTPUT drop as EPERM on sendto.
            except (socket.timeout, PermissionError):
                if expected != 'blocked':
                    raise
    print(f'UID {os.getuid()} TCP and UDP {expected} for {address}')


if __name__ == '__main__':
    if sys.argv[1] == 'serve':
        serve(sys.argv[2])
    elif sys.argv[1] == 'established':
        established(sys.argv[2])
    else:
        probe(*sys.argv[1:])
