# Network and cloud

Day-to-day show control is **local TCP port 8087**. The hub does not need internet access for power, themes, color, music, playlist, timer, or the paired-device list. Cloud services are used for official-app remote access, telemetry, and firmware updates.

## Local ports

A full TCP scan of a 2024 V2 hub found **only 8087/tcp open**. There is no HTTP or TLS listener for control. A TLS ClientHello is closed. The hub accepts one client at a time and drops an idle connection after about 2.1 seconds.

Any client (the official app, Home Assistant, or `tools/ool_client.py`) must be able to open a TCP connection to the hub on port **8087**. How you arrange that is up to your network:

- Typically the Home Assistant host and the hub are on the same LAN or VLAN.
- If they are on different VLANs or subnets, allow TCP 8087 from the Home Assistant host to the hub. Broadcast discovery will not cross that boundary unless you also reflect it; in that case, configure the hub by address or hostname instead.
- A DHCP reservation in your router (any brand) is a convenient way to keep the address stable. It is not required if you already have a reliable hostname or otherwise know the current address.
- The hub hardware supports Ethernet, 2.4 GHz Wi-Fi, or both during setup. Either path is fine as long as port 8087 is reachable.

UDP discovery is a broadcast to `255.255.255.255:8087` (`b0` / `b1`). That only reaches devices on the same layer-2 segment. mDNS is not required for the hub itself.

During first-time setup the official app may talk to a SoftAP on the hub. The app treats a peer address of `192.168.1.1` as that setup network, not as a home LAN address. BLE is used during provisioning; it is not the day-to-day control channel.

## Cloud endpoints

From the official Android app and the bundled firmware (not from a particular home DNS log):

| Role | Host |
|------|------|
| OTA CDN | `cdndraw.echo-xm.com` — production image `https://cdndraw.echo-xm.com/ool_ota.bin` |
| MQTT | `a9bt9m72hzndo-ats.iot.us-east-2.amazonaws.com` (AWS IoT over TLS) |
| NTP | `pool.ntp.org` (firmware) |

A legacy Baidu IoT URL still appears as a dead string in the app and is not the active path.

AWS IoT topics under `$aws/things/<hub_mac>/` include:

| Topic | Direction | Purpose |
|-------|-----------|---------|
| `cmd/app` | app → hub | Mirrored local commands as JSON |
| `cmd/hub` | hub → app | Status push |
| `pw` | both | Password get/set, versions |
| `rssi` | hub → app | Wi-Fi RSSI |
| `name` | both | Group name |
| `state` | hub → app | Hub state |
| `heartbeat` | hub → app | Liveness |
| `devicelist` | both | Bind/unbind lists |
| `request` | app → hub | Scan, **`hub_superreset`**, password, RSSI, misc commands |

If the hub can reach MQTT, those topics can change pairing and the password without a LAN client. That is one reason to keep the hub off the internet if you only use local control.

## Blocking internet access (optional)

Local control was tested with the hub prevented from reaching the public internet. The official app on the same local network, and the Home Assistant integration, continued to work. You do not have to do this.

If you want to isolate the hub, use whatever tool you already have, for example:

- A device-specific firewall or "block internet" rule on your router (any brand), IPv4 and IPv6.
- Parental-control or client-isolation features that can deny WAN access to one device.
- A DNS sinkhole (Pi-hole-style or your router's DNS filters) for `cdndraw.echo-xm.com` and `*.iot.us-east-2.amazonaws.com`, so a missed firewall hole cannot start an OTA or MQTT session.

A stable address (a DHCP reservation is one option) makes a device-specific rule easier to keep. You do not need a particular VLAN layout; if you already use a guest or IoT segment, you can place the hub there only if Home Assistant can still reach TCP 8087.

A bare `a6 bb` with no URL does not start an update. This project's clients never send firmware-update frames at all.

After you isolate the hub, confirm:

- A local status query (`a6 01`) still succeeds.
- Power off/on still works from Home Assistant or `tools/ool_client.py`.

The official app's **remote** (off-LAN) features will stop, which is expected.

## Official-app conflict

Because the hub has a single TCP slot, the official app and Home Assistant should not hold a connection at the same time. The integration opens a short session and closes it. If the app will not connect, force-quit it, wait a second or two, and try again. If port 8087 stops accepting connections entirely after a reconnect storm, power-cycle the hub; see [findings-log.md](findings-log.md).
