"""SSH Pilot Linux integration tests using disposable Unix sockets and IPv4 loopback."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
import logging
import os
from pathlib import Path
import socket
import stat
import struct
import sys
from tempfile import TemporaryDirectory

TIMEOUT = 3
TOKEN = 'a' * 43  # Public test fixture. No real daemon or user data.
LOOPBACK = '127.0.0.1'


def read_to_end(peer):
    peer.settimeout(TIMEOUT)
    data = bytearray()
    while chunk := peer.recv(128):
        data.extend(chunk)
        assert len(data) <= 256
    return bytes(data)


def no_connection(listener):
    listener.setblocking(False)
    try:
        extra, _ = listener.accept()
    except BlockingIOError:
        return
    extra.close()
    raise AssertionError('Unexpected connection')


def tcpconnect(app, root, listening, delay):
    # Keep the port bound for the refusal control to avoid a free-port race.
    listener, port = app['create_tcp_listener']()
    with listener:
        assert 0 < port < 65536 and listener.getsockname() == (LOOPBACK, port)
        if listening:
            listener.listen(1)
            listener.settimeout(TIMEOUT)
        timeout = (1, TIMEOUT)[delay]
        try:
            client = app['connect_tcp'](app['TcpEndpoint'](port, TOKEN), timeout=timeout)
        except ConnectionRefusedError:
            assert not listening
            return
        with client:
            assert listening and client.gettimeout() == timeout
            assert client.getpeername() == listener.getsockname()
            assert client.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY) == 1
            server, address = listener.accept()
            with server:
                assert address == client.getsockname() and address[0] == LOOPBACK


def tcpwrite(app, root, token_id, payload_id):
    # Exercise the TCP branch with Linux sockets and the release's endpoint file.
    app['USES_TCP_ENDPOINT'] = True
    token = (TOKEN, 'b' * 43, 'short')[token_id]
    payload = (b'', b'\x00fixture\n')[payload_id]
    path = root / 'endpoint.json'
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((LOOPBACK, 0))
        listener.listen(1)
        listener.settimeout(TIMEOUT)
        endpoint = app['TcpEndpoint'](listener.getsockname()[1], token)
        app['publish_tcp_endpoint'](path, endpoint)
        try:
            client = app['connect'](path, timeout=TIMEOUT)
        except app['EndpointUnavailableError']:
            assert token_id == 2
            no_connection(listener)
            return
        with client:
            assert token_id != 2
            client.sendall(payload)
            client.shutdown(socket.SHUT_WR)
            server, address = listener.accept()
            with server:
                assert address == client.getsockname()
                assert read_to_end(server) == b'SSHPILOT-AUTH ' + token.encode('ascii') + b'\n' + payload


def tcpread(app, root, value, previous):
    # Construct the wire bytes independently of the production preamble writer.
    header = b'SSHPILOT-AUTH ' + TOKEN.encode('ascii') + b'\n'
    suffix = b'\x00next'
    stream = (header + suffix, header.replace(b'a', b'b') + suffix, header[:-1], b'')[value]
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((LOOPBACK, 0))
        listener.listen(1)
        listener.settimeout(TIMEOUT)
        with socket.create_connection(listener.getsockname(), timeout=TIMEOUT) as sender:
            sender.sendall(stream)
            sender.shutdown(socket.SHUT_WR)
            peer, address = listener.accept()
            with peer:
                assert address == sender.getsockname()
                original = (None, 5)[previous]
                peer.settimeout(original)
                result = app['read_preamble_blocking'](peer, TOKEN, timeout=TIMEOUT)
                assert result is (value == 0)
                assert peer.gettimeout() == original
                assert read_to_end(peer) == (suffix if value < 2 else b'')


def unix_listener(path, state):
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if state != 2:  # Absent
            listener.bind(str(path))
            path.chmod(0o600)
        if state == 1:  # Stale
            listener.close()
        elif state == 0:
            listener.listen(4)
            listener.settimeout(TIMEOUT)
        return listener
    except BaseException:
        listener.close()
        raise


def unixconnect(app, root, state, delay):
    path = root / 'service.sock'
    timeout = (1, TIMEOUT)[delay]
    with unix_listener(path, state) as listener:
        try:
            client = app['connect'](path, timeout=timeout)
        except FileNotFoundError:
            assert state == 2
            return
        except ConnectionRefusedError:
            assert state == 1
            return
        with client:
            assert state == 0 and client.gettimeout() == timeout
            client.sendall(b'fixture')
            client.shutdown(socket.SHUT_WR)
            with listener.accept()[0] as peer:
                assert read_to_end(peer) == b'fixture'


def unixprepare(app, root, state, permissions):
    path = root / 'daemon.sock'
    with unix_listener(path, min(state, 2)) as listener:
        if state == 2:
            path.write_bytes(b'keep')
        if state == 3:
            (root / 'target').write_bytes(b'keep')
            path.symlink_to('target')
        inode = path.lstat().st_ino
        root.chmod((0o700, 0o750)[permissions])
        try:
            app['prepare_socket_path'](path, probe_timeout=TIMEOUT)
        except app['SocketSecurityError']:
            assert permissions or state >= 2
        except app['DaemonAlreadyRunningError']:
            assert not permissions and state == 0
            with listener.accept()[0] as peer:
                assert read_to_end(peer) == b''
        else:
            assert not permissions and state == 1 and not os.path.lexists(path)
            return
        assert path.lstat().st_ino == inode
        if state >= 2:
            assert path.read_bytes() == b'keep'
        if state == 0:
            no_connection(listener)


def unixowner(app, root, state, repeat):
    path = root / 'owner.sock'
    with unix_listener(path, state) as listener:
        for _ in range(1 + repeat):
            observed = app['probe_socket_owner'](path, timeout=TIMEOUT)
            assert observed == ((True, os.getpid()) if state == 0 else (False, None))
            if state == 0:
                with listener.accept()[0] as peer:
                    assert read_to_end(peer) == b''
        if state == 0:
            no_connection(listener)
        assert path.exists() == (state != 2)


def unixsweep(app, root, state, guard):
    path = root / ('sshpilotd.sock' if guard == 3 else 'askpass-test.sock')
    with unix_listener(path, state) as listener:
        if guard == 2:
            path.chmod(0o660)
        protected = [path] if guard == 1 else []
        removed = app['sweep_stale_askpass_sockets'](
            root, protect_paths=protected, probe_timeout=TIMEOUT)
        delete = state == 1 and guard == 0
        assert removed == int(delete) and path.exists() == (not delete)
        if state == 0:
            if guard == 0:
                with listener.accept()[0] as peer:
                    assert read_to_end(peer) == b''
            no_connection(listener)


# Exact release excerpts select a fixed test and the complete input domain.
PROFILES = {
    '42bede4da3148db83e8ad8f1012a0dd52cae58c39828bf891e387b3b98ab9dd5': (tcpconnect, 2, 2),
    'd0c94f438b16b68b5a0d7a3e28ac7632b070d04f76c377c48a50a1a1c368d8ec': (tcpwrite, 3, 2),
    '0fcb06b34936b50f8083019601203f6bc80cb54fde008de6437339dadc903232': (unixconnect, 3, 2),
    '55b4fb3f8fca4655accca870589fa98b05fe938f71fa95acb1e3862b58802c2a': (tcpread, 4, 2),
    '1c7693ba8ac0cc2e1a314d69450fafdead50ffe4dcfc3fec4143f4ef3fa177e8': (unixprepare, 4, 2),
    '112f0ea9ed6d9044355b89e76b197c3eef18641861cd22e10e80223110569aef': (unixowner, 3, 2),
    '40276cd1df61c83077a3bcd5d73df7e92120316e9fb58d13e56f33956c6ba4ed': (unixsweep, 2, 4),
}


def main(args):
    if not __debug__ or sys.platform != 'linux':
        return 2
    raw = Path('reviewed.inc').read_bytes()
    profile = PROFILES.get(sha256(raw).hexdigest())
    if not profile:
        return 2
    run, rows, cols = profile
    cases = {(str(i), str(j)): (i, j) for i, j in product(range(rows), range(cols))}
    if args and args not in cases:
        return 2
    code = compile(raw, 'reviewed.inc', 'exec')
    for pair in [cases[args]] if args else cases.values():
        # Supply only the Linux context required by the isolated excerpts.
        app = dict(__name__='__main__', socket=socket, os=os, logging=logging, stat=stat,
                   sys=sys, struct=struct, _TCP=False, USES_TCP_ENDPOINT=False)
        exec(code, app)
        with TemporaryDirectory(dir='.') as private:
            # Relative paths avoid Unix socket path limits on long checkout paths.
            root = Path(Path(private).name) / 'run'
            root.mkdir(mode=0o700)
            run(app, root, *pair)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main(tuple(sys.argv[1:])))
    except AssertionError:
        raise SystemExit(1)
    except Exception:
        raise SystemExit(2)
