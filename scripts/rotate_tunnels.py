#!/usr/bin/env python3
"""ssh -R tunnel-pool supervisor skeleton (box side).

Keeps WANT reverse tunnels from this box to the VPS. Each tunnel maps a
VPS loopback port <TUNNEL_PORT_n> to the local egress SOCKS
127.0.0.1:<EGRESS_SOCKS_PORT>.

Design rules distilled from production use:
- Pool, not single: one tunnel dying must not drop the node
  (the VPS relay load-balances across the pool).
- Rotate BEFORE the platform kills long connections: MAX_AGE must be
  well below the observed kill window.
- Make-before-break: a replacement must pass an end-to-end
  generate_204 probe run ON THE VPS before the old tunnel is retired.
- Stagger rotation: never recycle all tunnels in the same pass.
- Fast loop (seconds), single-instance lock, log to file.
"""
import fcntl
import os
import subprocess
import time

VPS_SSH_ALIAS = "<VPS_SSH_ALIAS>"
SSH_CONFIG = os.path.expanduser("~/.ssh/config")
EGRESS_SOCKS_PORT = "<EGRESS_SOCKS_PORT>"  # int in real deployment
TUNNEL_PORTS = ["<TUNNEL_PORT_1>", "<TUNNEL_PORT_2>", "<TUNNEL_PORT_3>",
                "<TUNNEL_PORT_4>", "<TUNNEL_PORT_5>", "<TUNNEL_PORT_6>"]
WANT = 3
MAX_AGE = 240          # seconds; tune below the platform kill window
LOOP = 2               # seconds
VERIFY_TIMEOUT = 40


def start_tunnel(port):
    cmd = ["ssh", "-F", SSH_CONFIG, "-N",
           "-o", "ExitOnForwardFailure=yes",
           "-o", "ServerAliveInterval=15",
           "-o", "ServerAliveCountMax=2",
           "-o", "ConnectTimeout=20",
           "-R", f"127.0.0.1:{port}:127.0.0.1:{EGRESS_SOCKS_PORT}",
           VPS_SSH_ALIAS]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    return {"port": port, "proc": proc, "born": time.time(), "verified": False}


def verify_on_vps(port):
    """End-to-end probe executed on the VPS through the tunnel's SOCKS."""
    cmd = ["ssh", "-F", SSH_CONFIG, "-o", "ConnectTimeout=20", VPS_SSH_ALIAS,
           f"curl -s -m 15 --socks5-hostname 127.0.0.1:{port} "
           "-o /dev/null -w '%{http_code}' http://www.gstatic.com/generate_204"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=VERIFY_TIMEOUT)
        return out.stdout.strip() == "204"
    except subprocess.TimeoutExpired:
        return False


def main():
    lock = open("/tmp/tunnel-pool.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # single instance
    tunnels = {}  # port -> tunnel dict

    while True:
        now = time.time()
        # reap dead, verify fresh
        for port in list(tunnels):
            t = tunnels[port]
            if t["proc"].poll() is not None:
                del tunnels[port]
            elif not t["verified"] and now - t["born"] > 6:
                t["verified"] = verify_on_vps(port)
                if not t["verified"]:
                    t["proc"].terminate()
                    del tunnels[port]
        # top up the pool
        live = [t for t in tunnels.values() if t["verified"]]
        if len(live) < WANT:
            for port in TUNNEL_PORTS:
                if port not in tunnels:
                    tunnels[port] = start_tunnel(port)
                    break
        # rotate the oldest verified tunnel when it ages out,
        # but only if a verified replacement already exists
        elif live:
            oldest = min(live, key=lambda t: t["born"])
            spare = [p for p in TUNNEL_PORTS if p not in tunnels]
            if now - oldest["born"] > MAX_AGE and spare:
                tunnels[spare[0]] = start_tunnel(spare[0])
                # old tunnel is retired on a later pass, after the
                # replacement verifies (make-before-break)
                oldest["retire_after_verify"] = spare[0]
        for t in list(tunnels.values()):
            rp = t.get("retire_after_verify")
            if rp and tunnels.get(rp, {}).get("verified"):
                t["proc"].terminate()
                del tunnels[t["port"]]
        time.sleep(LOOP)


if __name__ == "__main__":
    main()
