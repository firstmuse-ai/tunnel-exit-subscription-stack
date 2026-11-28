#!/usr/bin/env python3
"""CONNECT-only egress SOCKS5 forwarder skeleton (box side).

Accepts SOCKS5 (no auth, loopback only) and forwards every connection
via an HTTP CONNECT tunnel through the box's egress proxy
(env HTTPS_PROXY, which carries its own Proxy-Authorization).

Why CONNECT-only: some egress proxies do not forward plain-HTTP proxy
requests at all, and an xray `http` outbound through them hangs on
port 80. CONNECT works for all target ports. Exit IP = whatever the
egress proxy exits as; verify TLS behaviour of that exit before
delivering it as a general node (README dead end D2).
"""
import base64
import os
import select
import socket
import threading
from urllib.parse import urlsplit

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = int(os.environ.get("EGRESS_SOCKS_PORT", "0"))  # set in deployment


def proxy_parts():
    u = urlsplit(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"))
    if not (u.hostname and u.port):
        raise SystemExit("HTTPS_PROXY env missing/invalid")
    auth = ""
    if u.username:
        raw = f"{u.username}:{u.password or ''}".encode()
        auth = "Proxy-Authorization: Basic " + base64.b64encode(raw).decode() + "\r\n"
    return u.hostname, u.port, auth


P_HOST, P_PORT, P_AUTH = proxy_parts()


def recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("eof")
        buf += chunk
    return buf


def open_tunnel(target_host, target_port):
    s = socket.create_connection((P_HOST, P_PORT), timeout=20)
    req = (f"CONNECT {target_host}:{target_port} HTTP/1.1\r\n"
           f"Host: {target_host}:{target_port}\r\n"
           f"{P_AUTH}Proxy-Connection: keep-alive\r\n\r\n").encode()
    s.sendall(req)
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = s.recv(4096)
        if not chunk:
            raise ConnectionError("proxy closed during CONNECT")
        buf += chunk
    head, _, rest = buf.partition(b"\r\n\r\n")
    if b" 200" not in head.split(b"\r\n")[0]:
        s.close()
        raise ConnectionError(f"CONNECT refused: {head.splitlines()[0]!r}")
    s.settimeout(None)
    return s, rest


def relay(a, b, initial=b""):
    if initial:
        b.sendall(initial)
    a.setblocking(False)
    b.setblocking(False)
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 300)
            if not r:
                break
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.close()
            except OSError:
                pass


def handle(client):
    # Minimal SOCKS5 CONNECT handshake; extend address parsing
    # (IPv4 / domain / IPv6) for production use.
    try:
        client.settimeout(20)
        ver, nmethods = recv_exact(client, 2)
        if ver != 5:
            return
        recv_exact(client, nmethods)
        client.sendall(b"\x05\x00")
        ver, cmd, _, atyp = recv_exact(client, 4)
        if ver != 5 or cmd != 1:
            client.sendall(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
            return
        if atyp == 1:
            host = socket.inet_ntoa(recv_exact(client, 4))
        elif atyp == 3:
            ln = recv_exact(client, 1)[0]
            host = recv_exact(client, ln).decode()
        else:
            return
        port = int.from_bytes(recv_exact(client, 2), "big")
        upstream, rest = open_tunnel(host, port)
        client.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
        client.settimeout(None)
        relay(client, upstream, rest)
    except (ConnectionError, OSError):
        try:
            client.close()
        except OSError:
            pass


def main():
    if not LISTEN_PORT:
        raise SystemExit("set EGRESS_SOCKS_PORT")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(128)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()


if __name__ == "__main__":
    main()
