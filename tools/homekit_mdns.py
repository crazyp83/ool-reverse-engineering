#!/usr/bin/env python3
"""Optional advanced example: republish Home Assistant's HomeKit (_hap._tcp)
advertisement from a NAT container host.

Most installations do not need this. Home Assistant OS and host-networked
containers typically advertise mDNS correctly. Use an mDNS reflector when
Home Assistant and Apple devices are on different VLANs.

This script is one example for a container runtime that puts Home Assistant
on a private NAT network (seen on some macOS and Windows Docker setups). It
reads HAP TXT records from a running container and advertises them on the
host with the macOS `dns-sd` tool at HOST_IP:21063. Publish the HomeKit
port to the host first.

Environment:
    HA_CONTAINER   Docker container name (default: homeassistant)
    HOST_IP        Host address that Apple devices can reach (required)
    HOST_PORT      Published HomeKit port (default: 21063)
"""
from __future__ import annotations

import json, os, socket, subprocess, sys, time

HOST_IP = os.environ.get("HOST_IP", "")
HOST_PORT = int(os.environ.get("HOST_PORT", "21063"))
CONTAINER = os.environ.get("HA_CONTAINER", "homeassistant")
SERVICE_TYPE = "_hap._tcp"


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", "exec", CONTAINER, *args], text=True)


def hap_info() -> dict | None:
    script = r"""
import json, time
from zeroconf import Zeroconf, ServiceBrowser
found = {}
def on_change(zc, type_, name, state_change):
    if state_change.name not in ("Added", "Updated"):
        return
    info = zc.get_service_info(type_, name)
    if not info:
        return
    props = {}
    for k, v in (info.properties or {}).items():
        key = k.decode() if isinstance(k, bytes) else str(k)
        val = v.decode() if isinstance(v, bytes) else ("" if v is None else str(v))
        props[key] = val
    found["name"] = name
    found["port"] = info.port
    found["props"] = props
zc = Zeroconf()
browser = ServiceBrowser(zc, "_hap._tcp.local.", handlers=[on_change])
for _ in range(25):
    if found:
        break
    time.sleep(0.2)
zc.close()
print(json.dumps(found or {}))
"""
    try:
        raw = docker("python3", "-c", script)
        data = json.loads(raw.strip().splitlines()[-1])
        return data or None
    except Exception as exc:
        print("hap_info failed:", exc, file=sys.stderr)
        return None


def advertise(info: dict) -> int:
    name = info.get("name") or "Orchestra of Lights._hap._tcp.local."
    short = name.replace("._hap._tcp.local.", "").replace("._hap._tcp.local", "")
    props = info.get("props") or {}
    txt = [f"{k}={v}" for k, v in props.items()]
    cmd = [
        "dns-sd", "-P", short, SERVICE_TYPE, "local",
        str(HOST_PORT), "ool-homekit.local", HOST_IP, *txt,
    ]
    print("Advertising:", short, SERVICE_TYPE, HOST_IP, HOST_PORT, "txt=", txt)
    proc = subprocess.Popen(cmd)
    return proc.pid


def port_open() -> bool:
    try:
        with socket.create_connection((HOST_IP, HOST_PORT), 1.5):
            return True
    except OSError:
        return False


def main() -> int:
    if not HOST_IP:
        sys.exit("set HOST_IP to the LAN address of the Docker host")
    if not port_open():
        print(f"warning: {HOST_IP}:{HOST_PORT} is not accepting connections; "
              "publish the HomeKit port from the container first", file=sys.stderr)
    info = None
    for _ in range(30):
        info = hap_info()
        if info:
            break
        time.sleep(2)
    if not info:
        sys.exit("could not read a _hap._tcp advertisement from the container")
    advertise(info)
    print("HomeKit bridge is being advertised. Leave this process running.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
