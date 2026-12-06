# Tools

- `ool_client.py` — stand-alone TCP client for the hub. Password from `OOL_BIND_KEY`, host from `--host` or `OOL_HOST`. Live commands require `--yes-send`. Dangerous frames are refused. Run `python tools/ool_client.py selftest` offline.
- `devlist.py` — read-only paired-device list (`a5 00 01`). Device key suffixes are redacted unless you pass `--show-keys`.
- `homekit_mdns.py` — optional advanced example that republishes Home Assistant's HomeKit advertisement from a NAT container host using macOS `dns-sd`. Most installs do not need this; see [docs/home-assistant.md](../docs/home-assistant.md).
