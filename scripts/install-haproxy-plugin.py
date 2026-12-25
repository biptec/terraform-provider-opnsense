#!/usr/bin/env python3

"""Install the exact os-haproxy candidate in the running OPNsense CI guest."""

import base64
import json
import os
import re
import select
import socket
import sys
import time

QEMU_GA_SOCKET = os.environ.get("QEMU_GA_SOCKET", "/tmp/qemu-virtserialport.sock")
COMMIT = os.environ.get("OPNSENSE_HAPROXY_PLUGIN_COMMIT", "")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def send(command, timeout=10):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        client.connect(QEMU_GA_SOCKET)
        client.sendall((json.dumps(command) + "\n").encode())
        response = b""
        while b"\n" not in response:
            ready, _, _ = select.select([client], [], [], timeout)
            if not ready:
                raise TimeoutError("QEMU guest agent response timed out")
            chunk = client.recv(65536)
            if not chunk:
                break
            response += chunk
    payload = json.loads(response.decode().strip())
    if "error" in payload:
        raise RuntimeError(payload["error"].get("desc", "guest agent error"))
    return payload.get("return", {})


def guest_exec(script):
    result = send({
        "execute": "guest-exec",
        "arguments": {
            "path": "/bin/sh",
            "arg": ["-c", script],
            "capture-output": True,
        },
    })
    pid = result["pid"]
    deadline = time.time() + 900
    while time.time() < deadline:
        status = send({"execute": "guest-exec-status", "arguments": {"pid": pid}})
        if status.get("exited"):
            stdout = base64.b64decode(status.get("out-data", "")).decode(errors="replace")
            stderr = base64.b64decode(status.get("err-data", "")).decode(errors="replace")
            if status.get("exitcode", 1) != 0:
                # Build output contains no credentials, but cap it to keep CI useful.
                detail = stdout[-5000:] + "\n" + stderr[-3000:]
                raise RuntimeError(f"os-haproxy installation failed:\n{detail}")
            return stdout
        time.sleep(2)
    raise TimeoutError("os-haproxy installation timed out")


def build_install_script(commit):
    return f"""set -eu
if [ ! -d /usr/plugins/.git ]; then
    opnsense-code plugins
fi
git -C /usr/plugins fetch --depth 1 https://github.com/biptec/opnsense-plugins.git {commit}
git -C /usr/plugins checkout --detach FETCH_HEAD
# Resolve runtime packages before the plugin Makefile queries their metadata.
pkg install -y haproxy32 py313-haproxy-cli
make -C /usr/plugins/net/haproxy upgrade
pkg info -e 'os-haproxy-*'
version=$(pkg query '%v' os-haproxy)
test -n "$version"
installed_hash=$(pkg query '%At:%Av' os-haproxy | sed -n 's/^product_hash://p')
test -n "$installed_hash"
case "{commit}" in
    "$installed_hash"*) ;;
    *) echo "installed os-haproxy hash does not match requested commit" >&2; exit 1 ;;
esac
test -f /usr/local/opnsense/mvc/app/models/OPNsense/HAProxy/HAProxy.xml
# The clean CI guest starts configd before plugin installation. Load the
# newly installed actions and render the actual candidate, including when
# the service is disabled. Never create an empty stand-in for the template.
service configd restart
test -S /var/run/configd.socket
configctl template reload OPNsense/HAProxy
if ! test -s /usr/local/etc/haproxy.conf.staging; then
    echo "Missing HAProxy staging configuration after template render" >&2
    pkg info -x '^(haproxy|python|py[0-9]+-(Jinja2|jinja2|haproxy-cli))' >&2 || true
    grep -iE 'template|jinja|exception|error' /var/log/configd/latest.log | tail -12 >&2 || true
    exit 1
fi
/usr/local/sbin/haproxy -c -f /usr/local/etc/haproxy.conf.staging
"""


def main():
    if not COMMIT_RE.fullmatch(COMMIT):
        raise RuntimeError("OPNSENSE_HAPROXY_PLUGIN_COMMIT must be a full Git commit SHA")
    guest_exec(build_install_script(COMMIT))
    print(f"Installed os-haproxy candidate {COMMIT[:12]}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
